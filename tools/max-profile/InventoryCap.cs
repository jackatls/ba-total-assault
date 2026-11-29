using Microsoft.Data.Sqlite;
using Microsoft.EntityFrameworkCore;
using Schale.Data;
using System.Text.Json;

public static class InventoryCap {
    static SchaleDataContext Open(string database)=>new(new DbContextOptionsBuilder<SchaleDataContext>().UseSqlite(new SqliteConnectionStringBuilder{DataSource=database,Mode=SqliteOpenMode.ReadWrite}.ToString()).Options);
    public static void Run(string database,long uid,long cap,string mode) {
        if(cap<1||cap>9999||!new[]{"test","apply"}.Contains(mode))throw new ArgumentException("inventory-cap <database> <uid> <1..9999> test|apply");
        SQLitePCL.Batteries_V2.Init();
        var directory=Path.Combine(Path.GetDirectoryName(database)!,"Backups","inventory-cap");Directory.CreateDirectory(directory);
        var backup=ProfileDatabase.Backup(database,directory);
        if(mode=="test") {
            var before=PreservedState(backup,uid);
            Apply(backup,uid,cap);Verify(backup,uid,cap);
            var first=ProfileDatabase.FullFingerprint(backup);
            Apply(backup,uid,cap);Verify(backup,uid,cap);
            if(first!=ProfileDatabase.FullFingerprint(backup)||before!=PreservedState(backup,uid))throw new InvalidDataException("Unexpected inventory cap side effect");
            Console.WriteLine("PASS: reduced stacks, repeat apply stable, worn equipment/profile/currency/bindings/other accounts preserved in isolated copy.");
        } else {Apply(database,uid,cap);Verify(database,uid,cap);Console.WriteLine("Inventory cap applied; backup: "+backup);}
    }
    static string PreservedState(string database,long uid) {
        using var db=Open(database);
        var allItems=db.Items.AsNoTracking().OrderBy(x=>x.ServerId).ToArray();
        var allEquipment=db.Equipments.AsNoTracking().OrderBy(x=>x.ServerId).ToArray();
        foreach(var x in allItems.Where(x=>x.AccountServerId==uid))x.StackCount=0;
        foreach(var x in allEquipment.Where(x=>x.AccountServerId==uid&&x.BoundCharacterServerId==0))x.StackCount=0;
        return JsonSerializer.Serialize(new{items=allItems,equipment=allEquipment,accounts=db.Accounts.AsNoTracking().OrderBy(x=>x.ServerId).ToArray(),students=db.Characters.AsNoTracking().OrderBy(x=>x.ServerId).ToArray(),weapons=db.Weapons.AsNoTracking().OrderBy(x=>x.ServerId).ToArray(),gears=db.Gears.AsNoTracking().OrderBy(x=>x.ServerId).ToArray(),currency=db.Currencies.AsNoTracking().OrderBy(x=>x.ServerId).ToArray()});
    }
    static void Apply(string database,long uid,long cap) {
        using var db=Open(database);using var transaction=db.Database.BeginTransaction();
        if(!db.Accounts.Any(x=>x.ServerId==uid))throw new InvalidOperationException("Account not found");
        var items=db.Items.Where(x=>x.AccountServerId==uid&&x.StackCount>cap).ToArray();
        var equipment=db.Equipments.Where(x=>x.AccountServerId==uid&&x.BoundCharacterServerId==0&&x.StackCount>cap).ToArray();
        foreach(var x in items)x.StackCount=cap;
        foreach(var x in equipment)x.StackCount=cap;
        db.SaveChanges();transaction.Commit();
        Console.WriteLine(JsonSerializer.Serialize(new{accountId=uid,cap,reducedItemStacks=items.Length,reducedEquipmentStacks=equipment.Length}));
    }
    static void Verify(string database,long uid,long cap) {
        using var db=Open(database);
        if(db.Items.Any(x=>x.AccountServerId==uid&&x.StackCount>cap)||db.Equipments.Any(x=>x.AccountServerId==uid&&x.BoundCharacterServerId==0&&x.StackCount>cap))throw new InvalidDataException("Inventory cap verification failed");
    }
}
