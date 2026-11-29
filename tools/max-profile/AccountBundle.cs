using System.IO.Compression;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using System.Text.Json.Serialization.Metadata;
using Microsoft.EntityFrameworkCore;
using Schale.Data;
using Schale.Data.GameModel;
using Schale.FlatData;

public sealed record SavedRow<T>(long SourceId,T Value);
public sealed record SavedAccount(string Nickname,string? CallName,int Level,long Exp,long RepresentativeCharacter);
public sealed record SavedBundle(int Format,string Version,SavedAccount Account,Dictionary<CurrencyTypes,long> Currencies,
    SavedRow<CharacterDBServer>[] Characters,SavedRow<EquipmentDBServer>[] Equipment,SavedRow<WeaponDBServer>[] Weapons,
    SavedRow<GearDBServer>[] Gears,SavedRow<ItemDBServer>[] Items,EchelonDBServer[] Echelons,
    CampaignStageHistoryDBServer[]? CampaignStages=null);

public static class AccountBundle {
    static readonly Dictionary<Type,string[]> Allowed=new() {
        [typeof(CharacterDBServer)]="UniqueId StarGrade Level Exp FavorRank FavorExp PublicSkillLevel ExSkillLevel PassiveSkillLevel ExtraPassiveSkillLevel LeaderSkillLevel IsFavorite EquipmentServerIds PotentialStats EquipmentSlotAndDBIds".Split(' '),
        [typeof(EquipmentDBServer)]="UniqueId StackCount Level Exp Tier BoundCharacterServerId".Split(' '),
        [typeof(WeaponDBServer)]="UniqueId Level Exp StarGrade BoundCharacterServerId".Split(' '),
        [typeof(GearDBServer)]="UniqueId Level Exp Tier SlotIndex BoundCharacterServerId".Split(' '),
        [typeof(ItemDBServer)]="UniqueId StackCount".Split(' '),
        [typeof(CampaignStageHistoryDBServer)]="StoryUniqueId ChapterUniqueId StageUniqueId TacticClearCountWithRankSRecord ClearTurnRecord BestStarRecord Star1Flag Star2Flag Star3Flag LastPlay TodayPlayCount TodayPurchasePlayCountHardStage FirstClearRewardReceive StarRewardReceive IsClearedEver TodayPlayCountForUI".Split(' '),
        [typeof(EchelonDBServer)]="EchelonType EchelonNumber ExtensionType LeaderServerId MainSlotCount SupportSlotCount MainSlotServerIds SupportSlotServerIds TSSInteractionServerId UsingFlag IsUsing AllCharacterServerIds AllCharacterWithoutTSSServerIds AllCharacterWithEmptyServerIds BattleCharacterServerIds SkillCardMulliganCharacterIds CombatStyleIndex".Split(' ')
    };
    static JsonSerializerOptions Options() {
        var resolver=new DefaultJsonTypeInfoResolver();
        resolver.Modifiers.Add(info=> {
            if(!Allowed.TryGetValue(info.Type,out var fields)) return;
            for(var i=info.Properties.Count-1;i>=0;i--) if(!fields.Contains(info.Properties[i].Name)) info.Properties.RemoveAt(i);
        });
        return new(){TypeInfoResolver=resolver};
    }
    static SchaleDataContext Open(string file,bool readOnly=false)=>new(new DbContextOptionsBuilder<SchaleDataContext>().UseSqlite(new Microsoft.Data.Sqlite.SqliteConnectionStringBuilder{DataSource=file,Mode=readOnly?Microsoft.Data.Sqlite.SqliteOpenMode.ReadOnly:Microsoft.Data.Sqlite.SqliteOpenMode.ReadWrite}.ToString()).Options);
    static SavedBundle Read(string database,long uid) {
        using var db=Open(database,true);db.Database.OpenConnection();
        using var transaction=((Microsoft.Data.Sqlite.SqliteConnection)db.Database.GetDbConnection()).BeginTransaction(deferred:true);
        db.Database.UseTransaction(transaction);
        var a=db.Accounts.Single(x=>x.ServerId==uid);
        return new(1,"1.96.480345",new(a.Nickname,a.CallName,a.Level,a.Exp,a.RepresentCharacterServerId),
            db.Currencies.Single(x=>x.AccountServerId==uid).CurrencyDict,
            db.Characters.Where(x=>x.AccountServerId==uid).OrderBy(x=>x.UniqueId).AsEnumerable().Select(x=>new SavedRow<CharacterDBServer>(x.ServerId,x)).ToArray(),
            db.Equipments.Where(x=>x.AccountServerId==uid).OrderBy(x=>x.ServerId).AsEnumerable().Select(x=>new SavedRow<EquipmentDBServer>(x.ServerId,x)).ToArray(),
            db.Weapons.Where(x=>x.AccountServerId==uid).OrderBy(x=>x.ServerId).AsEnumerable().Select(x=>new SavedRow<WeaponDBServer>(x.ServerId,x)).ToArray(),
            db.Gears.Where(x=>x.AccountServerId==uid).OrderBy(x=>x.ServerId).AsEnumerable().Select(x=>new SavedRow<GearDBServer>(x.ServerId,x)).ToArray(),
            db.Items.Where(x=>x.AccountServerId==uid).OrderBy(x=>x.UniqueId).AsEnumerable().Select(x=>new SavedRow<ItemDBServer>(x.ServerId,x)).ToArray(),
            db.Echelons.Where(x=>x.AccountServerId==uid).OrderBy(x=>x.EchelonType).ThenBy(x=>x.EchelonNumber).ToArray(),
            db.CampaignStageHistories.Where(x=>x.AccountServerId==uid).OrderBy(x=>x.StageUniqueId).ToArray());
    }
    public static void Export(string database,long uid,string file) {
        var bundle=Read(database,uid);var json=JsonSerializer.SerializeToUtf8Bytes(bundle,Options());
        using var buffer=new MemoryStream();
        using(var zip=new GZipStream(buffer,CompressionLevel.SmallestSize,true)) zip.Write(json);
        Directory.CreateDirectory(Path.GetDirectoryName(file)!);
        File.WriteAllText(file,Convert.ToBase64String(buffer.ToArray())+"\n");
        var summary=new{format="gzip-base64-json-v1",version=bundle.Version,sha256=Convert.ToHexString(SHA256.HashData(buffer.ToArray())).ToLowerInvariant(),account=bundle.Account.Nickname,level=bundle.Account.Level,characters=bundle.Characters.Length,equipment=bundle.Equipment.Length,weapons=bundle.Weapons.Length,gears=bundle.Gears.Length,items=bundle.Items.Length,echelons=bundle.Echelons.Length,campaignStages=bundle.CampaignStages?.Length??0,containsLoginTokens=false,containsPublisherIdentity=false,scope="Account level, students, equipment, weapons, gear, items, currency balances, teams and campaign stage histories; freshly initialized account supplies other progress"};
        File.WriteAllText(file+".manifest.json",JsonSerializer.Serialize(summary,new JsonSerializerOptions{WriteIndented=true}));
        Console.WriteLine(JsonSerializer.Serialize(summary));
    }
    static SavedBundle Load(string file) {
        var packed=Convert.FromBase64String(File.ReadAllText(file).Trim());
        using var manifest=JsonDocument.Parse(File.ReadAllText(file+".manifest.json"));
        if(!Convert.ToHexString(SHA256.HashData(packed)).Equals(manifest.RootElement.GetProperty("sha256").GetString(),StringComparison.OrdinalIgnoreCase)) throw new InvalidDataException("Account bundle checksum mismatch");
        using var compressed=new MemoryStream(packed);using var zip=new GZipStream(compressed,CompressionMode.Decompress);
        var b=JsonSerializer.Deserialize<SavedBundle>(zip,Options())!;
        if(b.Format!=1 || b.Version!="1.96.480345" || b.Characters.Length==0) throw new InvalidDataException("Unsupported account bundle");
        return b;
    }
    public static void Import(string database,long uid,string file) {
        var bundle=Load(file);
        var backupDirectory=Path.Combine(Path.GetDirectoryName(database)!,"Backups");Directory.CreateDirectory(backupDirectory);
        ProfileDatabase.Backup(database,backupDirectory);
        using var db=Open(database);using var transaction=db.Database.BeginTransaction();
        var a=db.Accounts.Single(x=>x.ServerId==uid);
        // Import into an initialized target account; its publisher identity/session stays local.
        a.Nickname=bundle.Account.Nickname;a.CallName=bundle.Account.CallName;a.Level=bundle.Account.Level;a.Exp=bundle.Account.Exp;
        var currency=db.Currencies.Single(x=>x.AccountServerId==uid);
        currency.CurrencyDict=bundle.Currencies;currency.AccountLevel=a.Level;
        currency.UpdateTimeDict=bundle.Currencies.Keys.ToDictionary(x=>x,_=>a.GameSettings.ServerDateTime());
        var existing=db.Characters.Where(x=>x.AccountServerId==uid).ToDictionary(x=>x.UniqueId);
        var chars=new Dictionary<long,CharacterDBServer>();
        foreach(var saved in bundle.Characters) {
            var c=saved.Value;
            if(existing.TryGetValue(c.UniqueId,out var target)) {c.ServerId=target.ServerId;c.AccountServerId=uid;db.Entry(target).CurrentValues.SetValues(c);c=target;}
            else {c.AccountServerId=uid;c.ServerId=0;db.Characters.Add(c);}
            // Navigation IDs are rebuilt after equipment insertion.
            c.EquipmentServerIds=[];c.EquipmentSlotAndDBIds=[];
            chars.Add(saved.SourceId,c);
        }
        db.SaveChanges();
        long Character(long old)=>old==0?0:chars.TryGetValue(old,out var c)?c.ServerId:throw new InvalidDataException("Unknown character reference "+old);
        db.Equipments.RemoveRange(db.Equipments.Where(x=>x.AccountServerId==uid));
        db.Weapons.RemoveRange(db.Weapons.Where(x=>x.AccountServerId==uid));
        db.Gears.RemoveRange(db.Gears.Where(x=>x.AccountServerId==uid));
        db.Items.RemoveRange(db.Items.Where(x=>x.AccountServerId==uid));
        db.Echelons.RemoveRange(db.Echelons.Where(x=>x.AccountServerId==uid));db.SaveChanges();
        var eq=new Dictionary<long,EquipmentDBServer>();
        foreach(var saved in bundle.Equipment) {var e=saved.Value;e.ServerId=0;e.AccountServerId=uid;e.BoundCharacterServerId=Character(e.BoundCharacterServerId);db.Equipments.Add(e);eq.Add(saved.SourceId,e);}
        foreach(var saved in bundle.Weapons) {var w=saved.Value;w.ServerId=0;w.AccountServerId=uid;w.BoundCharacterServerId=Character(w.BoundCharacterServerId);db.Weapons.Add(w);}
        foreach(var saved in bundle.Gears) {var g=saved.Value;g.ServerId=0;g.AccountServerId=uid;g.BoundCharacterServerId=Character(g.BoundCharacterServerId);db.Gears.Add(g);}
        foreach(var saved in bundle.Items) {var i=saved.Value;i.ServerId=0;i.AccountServerId=uid;db.Items.Add(i);}
        db.SaveChanges();
        // Reload source because adding new students reused the deserialized row object.
        foreach(var saved in Load(file).Characters) {
            var c=chars[saved.SourceId];c.EquipmentServerIds=saved.Value.EquipmentServerIds.Select(id=>id==0?0:eq[id].ServerId).ToList();
            c.EquipmentSlotAndDBIds=saved.Value.EquipmentSlotAndDBIds.ToDictionary(x=>x.Key,x=>x.Value==0?0:eq[x.Value].ServerId);
        }
        foreach(var e in bundle.Echelons) {
            e.ServerId=0;e.AccountServerId=uid;e.LeaderServerId=Character(e.LeaderServerId);e.TSSInteractionServerId=Character(e.TSSInteractionServerId);
            e.MainSlotServerIds=e.MainSlotServerIds.Select(Character).ToList();e.SupportSlotServerIds=e.SupportSlotServerIds.Select(Character).ToList();
            e.AllCharacterServerIds=e.AllCharacterServerIds.Select(Character).ToList();e.AllCharacterWithoutTSSServerIds=e.AllCharacterWithoutTSSServerIds.Select(Character).ToList();
            e.AllCharacterWithEmptyServerIds=e.AllCharacterWithEmptyServerIds.Select(Character).ToList();e.BattleCharacterServerIds=e.BattleCharacterServerIds.Select(Character).ToList();
            e.IsUsing=false;e.UsingFlag=EchelonDBServer.EchelonStatusFlag.None;db.Echelons.Add(e);
        }
        var histories=db.CampaignStageHistories.Where(x=>x.AccountServerId==uid).ToDictionary(x=>x.StageUniqueId);
        foreach(var h in bundle.CampaignStages??[]) {
            if(histories.TryGetValue(h.StageUniqueId,out var target)) {h.ServerId=target.ServerId;h.AccountServerId=uid;db.Entry(target).CurrentValues.SetValues(h);}
            else {h.ServerId=0;h.AccountServerId=uid;db.CampaignStageHistories.Add(h);}
        }
        a.RepresentCharacterServerId=Character(bundle.Account.RepresentativeCharacter);
        db.SaveChanges();transaction.Commit();
        Console.WriteLine($"Imported {bundle.Characters.Length} students and inventory into local account {uid}; local identity retained. Backup saved.");
    }
    public static void Test(string database,long uid,string file) {
        var directory=Path.Combine(Path.GetDirectoryName(database)!,"Backups");Directory.CreateDirectory(directory);
        var copy=ProfileDatabase.Backup(database,directory);
        var sourceUid=uid;
        var originalAccount=JsonSerializer.Serialize(Read(copy,sourceUid),Options());
        using(var db=Open(copy)) {
            // A different account and newly allocated entity IDs exercise remapping.
            var target=new AccountDBServer(DateTimeOffset.UtcNow.ToUnixTimeMilliseconds()){Nickname="BundleImportTest",CallName="BundleImportTest",Level=1};
            db.Accounts.Add(target);db.SaveChanges();uid=target.ServerId;
            db.Currencies.Add(new AccountCurrencyDBServer(uid));db.SaveChanges();
        }
        Import(copy,uid,file);
        var imported=Read(copy,uid);var expected=Load(file);
        if(imported.Characters.Length<expected.Characters.Length || imported.Account.Level!=expected.Account.Level || imported.Items.Length!=expected.Items.Length || imported.Equipment.Length!=expected.Equipment.Length || imported.Weapons.Length!=expected.Weapons.Length || imported.Gears.Length!=expected.Gears.Length) throw new InvalidDataException("Imported bundle counts differ");
        var equipment=imported.Equipment.ToDictionary(x=>x.SourceId,x=>x.Value);
        foreach(var row in imported.Characters.Where(c=>expected.Characters.Any(x=>x.Value.UniqueId==c.Value.UniqueId))) {
            var original=expected.Characters.Single(x=>x.Value.UniqueId==row.Value.UniqueId).Value;
            if(row.Value.Level!=original.Level || row.Value.StarGrade!=original.StarGrade || row.Value.ExSkillLevel!=original.ExSkillLevel) throw new InvalidDataException("Student state mismatch");
            foreach(var id in row.Value.EquipmentServerIds.Where(id=>id!=0)) if(equipment[id].BoundCharacterServerId!=row.SourceId) throw new InvalidDataException("Equipment reference mismatch");
        }
        if(!expected.Currencies.OrderBy(x=>x.Key).SequenceEqual(imported.Currencies.OrderBy(x=>x.Key))) throw new InvalidDataException("Currency mismatch");
        foreach(var stage in expected.CampaignStages??[]) {
            var actual=(imported.CampaignStages??[]).Single(x=>x.StageUniqueId==stage.StageUniqueId);
            if(JsonSerializer.Serialize(stage,Options())!=JsonSerializer.Serialize(actual,Options()))throw new InvalidDataException("Campaign history mismatch");
        }
        if(originalAccount!=JsonSerializer.Serialize(Read(copy,sourceUid),Options())) throw new InvalidDataException("Source account changed during import");
        Import(copy,uid,file);
        var repeated=Read(copy,uid);
        if(repeated.Equipment.Length!=imported.Equipment.Length || repeated.Weapons.Length!=imported.Weapons.Length || repeated.Gears.Length!=imported.Gears.Length || repeated.Characters.Length!=imported.Characters.Length || repeated.CampaignStages?.Length!=imported.CampaignStages?.Length) throw new InvalidDataException("Repeat import duplicated rows");
        Console.WriteLine($"PASS: isolated bundle import into account {uid}, counts, levels, bindings and balances verified.");
    }
}
