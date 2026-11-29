using System.Text.Json;
using BlueArchiveAPI.Configuration;
using BlueArchiveAPI.Services;
using Schale.FlatData;
using Schale.Excel;
using Schale.Crypto;
using System.Reflection;
using System.Text;

if(args.Length==5 && args[0]=="inventory-cap") {
    InventoryCap.Run(Path.GetFullPath(args[1]),long.Parse(args[2]),long.Parse(args[3]),args[4]);
    return;
}
if(args.Length is 5 or 6 && args[0]=="raid-unlock") {
    RaidUnlock.Run(args[1],args[2],long.Parse(args[3]),args[4],args.Length==6?long.Parse(args[5]):null);
    return;
}
if(args.Length==5 && args[0]=="bundle") {
    SQLitePCL.Batteries_V2.Init();
    var operation=args[1];var database=Path.GetFullPath(args[2]);var uid=long.Parse(args[3]);var file=Path.GetFullPath(args[4]);
    if(operation=="export") AccountBundle.Export(database,uid,file);
    else if(operation=="import") AccountBundle.Import(database,uid,file);
    else if(operation=="test") AccountBundle.Test(database,uid,file);
    else throw new ArgumentException("bundle export|import|test <database> <account-id> <bundle-file>");
    return;
}
if (args.Length is < 4 or > 6) throw new ArgumentException("Usage: max-profile <server-dir> <key-file> <account-id> <output-dir> [plan|snapshot|test|apply|check] [database-override]");
var mode=args.Length>=5?args[4]:"plan";
if(!new[]{"plan","snapshot","test","apply","check"}.Contains(mode)) throw new ArgumentException("Invalid mode");
var server = Path.GetFullPath(args[0]);
var output = Path.GetFullPath(args[3]);
Directory.CreateDirectory(output);
var accountId = long.Parse(args[2]);
var config = JsonSerializer.Deserialize<Config>(File.ReadAllText(Path.Combine(server,"Config/Config.json")))!;
Config.Instance.ServerConfiguration = config.ServerConfiguration;
Environment.SetEnvironmentVariable("SHITTIM_EXCELDB_SQLCIPHER_KEY", File.ReadAllText(args[1]).Trim());
ExcelTableService.DumpedDir = Path.Combine(server,"Resources/Dumped");
ExcelTableService.ValidateExcelDbKey();
var excel = new ExcelTableService();
List<T> Table<T>(bool database = false) {
    var rows=excel.GetTable<T>(isExcelDB:database);
    if (rows.Count==0 || !excel.IsTableComplete<T>()) throw new InvalidDataException("Incomplete table: "+typeof(T).Name);
    return rows;
}
// The current encrypted ConstCommon .bytes layout differs from the pinned model.
// Read only named int caps using the installed client's own field-slot mapping.
var metadata=File.ReadAllBytes(Path.Combine(config.ServerConfiguration.ClientInstallDirectory,"BlueArchive_Data/il2cpp_data/Metadata/global-metadata.dat"));
if(BitConverter.ToUInt32(metadata,0)!=0xFAB11BAF) throw new InvalidDataException("Invalid client metadata");
(int Offset,int Size) Pair(int i)=>(BitConverter.ToInt32(metadata,8+i*8),BitConverter.ToInt32(metadata,12+i*8));
var strings=Pair(2);var propertyDefs=Pair(4);var types=Pair(19);
string Name(int index) {var start=strings.Offset+index;return Encoding.UTF8.GetString(metadata,start,Array.IndexOf(metadata,(byte)0,start)-start);}
var commonFields=new List<string>();
for(var pos=types.Offset;pos<types.Offset+types.Size;pos+=88) {
    if(Name(BitConverter.ToInt32(metadata,pos))!="ConstCommonExcel" || Name(BitConverter.ToInt32(metadata,pos+4))!="FlatData") continue;
    var first=BitConverter.ToInt32(metadata,pos+44);var count=BitConverter.ToUInt16(metadata,pos+66);
    for(var i=0;i<count;i++) {
        var name=Name(BitConverter.ToInt32(metadata,propertyDefs.Offset+(first+i)*20));
        // FlatData has public fields in schema order, with private raw getters
        // for encrypted types only. Count public fields, including bool fields.
        if(name!="ByteBuffer" && char.IsUpper(name[0])) commonFields.Add(name.EndsWith("Length")?name[..^6]:name);
    }
}
if(commonFields.Count<150 || commonFields[0]!="CampaignMainStageMaxRank") throw new InvalidDataException("ConstCommon client field layout unavailable");
var commonBytes=File.ReadAllBytes(Path.Combine(ExcelTableService.DumpedDir,"Excel/constcommonexceltable.bytes"));
TableEncryptionService.XOR("ConstCommonExcelTable",commonBytes);
int Int(int p)=>BitConverter.ToInt32(commonBytes,p);
int Short(int p)=>BitConverter.ToUInt16(commonBytes,p);
var root=Int(0); var rootV=root-Int(root); var vectorField=root+Short(rootV+4); var vector=vectorField+Int(vectorField);
if(Int(vector)!=1) throw new InvalidDataException("Expected one ConstCommon row");
var rowRef=vector+4;var row=rowRef+Int(rowRef);var rowV=row-Int(row);
var common=new ConstCommonExcelT();var properties=typeof(ConstCommonExcelT).GetProperties();
foreach(var name in new[]{"AccountMaxLevel","CharacterMaxLevel","ExSkillLevelMax","PublicSkillLevelMax","PassiveSkillLevelMax","ExtraPassiveSkillLevelMax","PotentialBonusStatMaxLevelMaxHP","PotentialBonusStatMaxLevelAttackPower","PotentialBonusStatMaxLevelHealPower"}) {
    var index=Array.FindIndex(properties,p=>p.Name==name);var slot=commonFields.IndexOf(name);
    if(slot<0 || 4+2*slot>=Short(rowV)) throw new InvalidDataException("Missing constant slot: "+name);
    var offset=Short(rowV+4+2*slot);
    if(offset==0) throw new InvalidDataException("Missing constant: "+name);
    var value=TableEncryptionService.Convert(Int(row+offset),TableEncryptionService.CreateKey("ConstCommon"));
    if(value<1 || value>1000) throw new InvalidDataException($"Invalid cap: {name}, slot={slot}, raw={Int(row+offset)}, decoded={value}");
    properties[index].SetValue(common,value);
}
var characters=Table<CharacterExcelT>().GetReleaseCharacters().DistinctBy(x=>x.Id).OrderBy(x=>x.Id).ToList();
var accountLevels=Table<AccountLevelExcelT>();
var characterLevels=Table<CharacterLevelExcelT>();
var favorLevels=Table<FavorLevelExcelT>();
var transcendence=Table<CharacterTranscendenceExcelT>();
var weapons=Table<CharacterWeaponExcelT>();
var gear=Table<CharacterGearExcelT>();
var equipment=Table<EquipmentExcelT>();
var items=Table<ItemExcelT>();
if(common.AccountMaxLevel>accountLevels.Max(x=>x.Level) || common.CharacterMaxLevel>characterLevels.Max(x=>x.Level)) throw new InvalidDataException("Constants exceed level tables");
var plan=ProfilePlan.Create(common,characters,transcendence,weapons,gear,equipment,items,checked((int)favorLevels.Max(x=>x.Level)));
var options=new JsonSerializerOptions{WriteIndented=true};
var result=new {
    accountId,
    caps=new{common.AccountMaxLevel,common.CharacterMaxLevel,accountTableMax=accountLevels.Max(x=>x.Level),characterTableMax=characterLevels.Max(x=>x.Level),favorTableMax=favorLevels.Max(x=>x.Level),
        common.ExSkillLevelMax,common.PublicSkillLevelMax,common.PassiveSkillLevelMax,common.ExtraPassiveSkillLevelMax,
        common.PotentialBonusStatMaxLevelMaxHP,common.PotentialBonusStatMaxLevelAttackPower,common.PotentialBonusStatMaxLevelHealPower},
    characters=characters.Select(c=>new{c.Id,c.DevName,c.MaxStarGrade,c.EquipmentSlot,c.IsPlayable,c.IsPlayableCharacter,c.ProductionStep,c.FavorLevelupType}),
    transcendence,weapons,gear,equipment,items,
};
File.WriteAllText(Path.Combine(output,"max-profile-tables.json"),JsonSerializer.Serialize(result,options));
Console.WriteLine(JsonSerializer.Serialize(new{accountId,result.caps,characters=characters.Count,weapons=weapons.Count,gear=gear.Count,equipment=equipment.Count,items=items.Count},options));
File.WriteAllText(Path.Combine(output,"profile-plan.json"),JsonSerializer.Serialize(plan,options));
var db=args.Length==6?Path.GetFullPath(args[5]):Path.Combine(server,"shittim.sqlite3");
if(mode=="snapshot") Console.WriteLine(ProfileDatabase.Backup(db,output));
if(mode=="test") {
    var copy=ProfileDatabase.Backup(db,output);
    var before=ProfileDatabase.UnrelatedFingerprint(copy,accountId);
    ProfileDatabase.Apply(copy,accountId,plan);
    var once=ProfileDatabase.FullFingerprint(copy);
    ProfileDatabase.Apply(copy,accountId,plan);
    if(once!=ProfileDatabase.FullFingerprint(copy)) throw new InvalidDataException("Repeated apply changed logical database contents");
    if(before!=ProfileDatabase.UnrelatedFingerprint(copy,accountId)) throw new InvalidDataException("Unrelated accounts or currencies changed");
    var verified=ProfileDatabase.Check(copy,accountId,plan);
    File.WriteAllText(Path.Combine(output,"profile-test.json"),JsonSerializer.Serialize(new{isolatedCopy=true,idempotent=true,unrelatedAccountsAndCurrenciesPreserved=true,verified},options));
    Console.WriteLine("PASS: snapshot apply, repeat idempotence, all bindings/caps, unrelated account and currency preservation.");
}
if(mode=="apply") {
    var backup=ProfileDatabase.Backup(db,output);
    ProfileDatabase.Apply(db,accountId,plan);
    var verified=ProfileDatabase.Check(db,accountId,plan);
    File.WriteAllText(Path.Combine(output,"profile-applied.json"),JsonSerializer.Serialize(new{accountId,backup,verified,appliedAt=DateTimeOffset.UtcNow},options));
    Console.WriteLine(JsonSerializer.Serialize(verified,options));
}
if(mode=="check") Console.WriteLine(JsonSerializer.Serialize(ProfileDatabase.Check(db,accountId,plan),options));
