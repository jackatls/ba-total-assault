using Microsoft.Data.Sqlite;
using Microsoft.EntityFrameworkCore;
using Schale.Data;
using Schale.Data.GameModel;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;

public static class ProfileDatabase {
    public static string FullFingerprint(string path)=>Fingerprint(path,null);
    public static string UnrelatedFingerprint(string path,long uid)=>Fingerprint(path,uid);
    static string Fingerprint(string path,long? excludeUid) {
        using var db=Open(path,true);
        using var connection=new SqliteConnection(Connection(path,true));connection.Open();
        var records=new List<string>();
        var mutations=new[]{typeof(AccountDBServer),typeof(CharacterDBServer),typeof(WeaponDBServer),typeof(GearDBServer),typeof(EquipmentDBServer),typeof(ItemDBServer)};
        foreach(var type in mutations.Append(typeof(AccountCurrencyDBServer))) {
            var entity=db.Model.FindEntityType(type)!;var table=entity.GetTableName()!;
            using var command=connection.CreateCommand();
            command.CommandText=$"SELECT * FROM [{table}]";
            if(excludeUid.HasValue && type!=typeof(AccountCurrencyDBServer)) {
                command.CommandText+=$" WHERE [{(type==typeof(AccountDBServer)?"ServerId":"AccountServerId")}] <> $uid";
                command.Parameters.AddWithValue("$uid",excludeUid.Value);
            }
            command.CommandText+=" ORDER BY rowid";
            using var reader=command.ExecuteReader();
            while(reader.Read()) {var values=new object[reader.FieldCount];reader.GetValues(values);records.Add(table+JsonSerializer.Serialize(values));}
        }
        return Convert.ToHexString(SHA256.HashData(Encoding.UTF8.GetBytes(string.Join("\n",records))));
    }
    static string Connection(string path,bool readOnly=false)=>new SqliteConnectionStringBuilder{DataSource=path,Mode=readOnly?SqliteOpenMode.ReadOnly:SqliteOpenMode.ReadWrite,DefaultTimeout=30}.ToString();
    static SchaleDataContext Open(string path,bool readOnly=false)=>new(new DbContextOptionsBuilder<SchaleDataContext>().UseSqlite(Connection(path,readOnly)).Options);
    public static string Backup(string database,string output) {
        var backup=Path.Combine(output,"before-max-"+DateTime.UtcNow.ToString("yyyyMMdd-HHmmss-fffffff")+".sqlite3");
        using var source=new SqliteConnection(Connection(database,true));source.Open();
        using var dest=new SqliteConnection(new SqliteConnectionStringBuilder{DataSource=backup}.ToString());dest.Open();
        source.BackupDatabase(dest);
        using var integrity=dest.CreateCommand();integrity.CommandText="PRAGMA integrity_check";
        if((string?)integrity.ExecuteScalar()!="ok") throw new InvalidDataException("Backup integrity check failed");
        return backup;
    }
    public static void Apply(string database,long uid,ProfilePlan plan) {
        using var db=Open(database);using var transaction=db.Database.BeginTransaction();
        var account=db.Accounts.Single(x=>x.ServerId==uid);
        account.Level=plan.AccountLevel;account.Exp=0;
        var characters=db.Characters.Where(x=>x.AccountServerId==uid).ToDictionary(x=>x.UniqueId);
        foreach(var p in plan.Students) {
            if(!characters.TryGetValue(p.Id,out var c)) {c=new CharacterDBServer(uid,p.Id);db.Characters.Add(c);characters.Add(p.Id,c);}
            c.Level=p.Level;c.Exp=0;c.StarGrade=p.Star;c.FavorRank=p.Favor;c.FavorExp=0;
            c.ExSkillLevel=p.Ex;c.PublicSkillLevel=p.Public;c.PassiveSkillLevel=p.Passive;c.ExtraPassiveSkillLevel=p.Extra;
            c.PotentialStats=new(p.Potential);
        }
        db.SaveChanges();
        var weapons=db.Weapons.Where(x=>x.AccountServerId==uid).ToList();
        var equipment=db.Equipments.Where(x=>x.AccountServerId==uid).ToList();
        var gears=db.Gears.Where(x=>x.AccountServerId==uid).ToList();
        var equipped=new Dictionary<long,List<EquipmentDBServer>>();
        foreach(var p in plan.Students) {
            var c=characters[p.Id];
            var weapon=weapons.SingleOrDefault(w=>w.BoundCharacterServerId==c.ServerId);
            if(weapon==null) {weapon=new(){AccountServerId=uid,BoundCharacterServerId=c.ServerId};db.Weapons.Add(weapon);}
            weapon.UniqueId=p.Id;weapon.StarGrade=p.WeaponStar;weapon.Level=p.WeaponLevel;weapon.Exp=0;
            var slots=new List<EquipmentDBServer>();
            for(var i=0;i<p.Equipment.Length;i++) {
                var slotId=c.EquipmentServerIds.ElementAtOrDefault(i);
                var item=equipment.SingleOrDefault(e=>e.ServerId==slotId && e.BoundCharacterServerId==c.ServerId);
                if(item==null) {item=new(){AccountServerId=uid,BoundCharacterServerId=c.ServerId};db.Equipments.Add(item);}
                var template=p.Equipment[i];item.UniqueId=template.Id;item.Tier=template.Tier;item.Level=template.Level;item.Exp=0;item.StackCount=1;
                slots.Add(item);
            }
            equipped[c.ServerId]=slots;
            if(p.Gear is {} g) {
                var gear=gears.SingleOrDefault(x=>x.BoundCharacterServerId==c.ServerId);
                if(gear==null) {gear=new(){AccountServerId=uid,BoundCharacterServerId=c.ServerId};db.Gears.Add(gear);}
                gear.UniqueId=g.Id;gear.Tier=g.Tier;gear.Level=g.Level;gear.Exp=0;gear.SlotIndex=4;
            }
        }
        var inventory=db.Items.Where(x=>x.AccountServerId==uid).ToDictionary(x=>x.UniqueId);
        foreach(var p in plan.Items) {
            if(!inventory.TryGetValue(p.Id,out var item)) {item=new(){AccountServerId=uid,UniqueId=p.Id};db.Items.Add(item);}
            item.StackCount=p.Amount;
        }
        foreach(var p in plan.EquipmentItems) {
            var item=equipment.SingleOrDefault(x=>x.BoundCharacterServerId==0 && x.UniqueId==p.Id);
            if(item==null) {item=new(){AccountServerId=uid,UniqueId=p.Id};db.Equipments.Add(item);}
            item.StackCount=p.Amount;item.Level=1;item.Tier=p.Tier;item.Exp=0;
        }
        db.SaveChanges();
        foreach(var c in characters.Values.Where(c=>equipped.ContainsKey(c.ServerId))) c.EquipmentServerIds=equipped[c.ServerId].Select(e=>e.ServerId).ToList();
        db.SaveChanges();
        // Validate the pending transaction before committing any account changes.
        Validate(db,uid,plan);
        transaction.Commit();
    }
    public static object Check(string database,long uid,ProfilePlan plan) {using var db=Open(database,true);return Validate(db,uid,plan);}
    static object Validate(SchaleDataContext db,long uid,ProfilePlan plan) {
        db.ChangeTracker.Clear();
        var a=db.Accounts.AsNoTracking().Single(x=>x.ServerId==uid);
        if(a.Level!=plan.AccountLevel) throw new InvalidDataException("Account level mismatch");
        var characters=db.Characters.AsNoTracking().Where(x=>x.AccountServerId==uid).ToDictionary(x=>x.UniqueId);
        var weapons=db.Weapons.AsNoTracking().Where(x=>x.AccountServerId==uid).ToList();
        var equipment=db.Equipments.AsNoTracking().Where(x=>x.AccountServerId==uid).ToDictionary(x=>x.ServerId);
        var gears=db.Gears.AsNoTracking().Where(x=>x.AccountServerId==uid).ToList();
        foreach(var p in plan.Students) {
            if(!characters.TryGetValue(p.Id,out var c) || c.Level!=p.Level || c.StarGrade!=p.Star || c.FavorRank!=p.Favor || c.ExSkillLevel!=p.Ex || c.PublicSkillLevel!=p.Public || c.PassiveSkillLevel!=p.Passive || c.ExtraPassiveSkillLevel!=p.Extra || p.Potential.Any(x=>!c.PotentialStats.TryGetValue(x.Key,out var value)||value!=x.Value)) throw new InvalidDataException("Character mismatch: "+p.Id);
            var w=weapons.Single(x=>x.BoundCharacterServerId==c.ServerId);
            if(w.UniqueId!=p.Id || w.Level!=p.WeaponLevel || w.StarGrade!=p.WeaponStar) throw new InvalidDataException("Weapon mismatch: "+p.Id);
            if(c.EquipmentServerIds.Count!=p.Equipment.Length) throw new InvalidDataException("Equipment slot count mismatch");
            for(var i=0;i<p.Equipment.Length;i++) {
                var e=equipment[c.EquipmentServerIds[i]];var t=p.Equipment[i];
                if(e.BoundCharacterServerId!=c.ServerId || e.UniqueId!=t.Id || e.Tier!=t.Tier || e.Level!=t.Level || e.StackCount!=1) throw new InvalidDataException("Equipment binding mismatch");
            }
            if(p.Gear is {} g) {
                var actual=gears.Single(x=>x.BoundCharacterServerId==c.ServerId);
                if(actual.UniqueId!=g.Id || actual.Tier!=g.Tier || actual.Level!=g.Level) throw new InvalidDataException("Gear mismatch");
            }
        }
        var items=db.Items.AsNoTracking().Where(x=>x.AccountServerId==uid).ToDictionary(x=>x.UniqueId);
        if(plan.Items.Any(p=>!items.TryGetValue(p.Id,out var item) || item.StackCount!=p.Amount)) throw new InvalidDataException("Inventory mismatch");
        foreach(var p in plan.EquipmentItems) if(equipment.Values.Single(x=>x.BoundCharacterServerId==0 && x.UniqueId==p.Id).StackCount!=p.Amount) throw new InvalidDataException("Equipment inventory mismatch");
        return new {accountId=uid,nickname=a.Nickname,accountLevel=a.Level,unlockedAndMaxed=plan.Students.Length,characterLevel=plan.Students.Select(x=>x.Level).Distinct().ToArray(),star=plan.Students.Select(x=>x.Star).Distinct().ToArray(),favor=plan.Students.Select(x=>x.Favor).Distinct().ToArray(),weapon=plan.Students.Select(x=>new{x.WeaponStar,x.WeaponLevel}).Distinct().ToArray(),equipment=plan.Students.SelectMany(x=>x.Equipment).Select(x=>new{x.Tier,x.Level}).Distinct().ToArray(),gears=plan.Students.Count(x=>x.Gear!=null),maxedInventoryItems=plan.Items.Length,maxedEquipmentItems=plan.EquipmentItems.Length,verified=true};
    }
}
