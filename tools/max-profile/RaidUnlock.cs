using System.Text.Json;
using BlueArchiveAPI.Configuration;
using BlueArchiveAPI.Services;
using Microsoft.EntityFrameworkCore;
using Microsoft.Data.Sqlite;
using Schale.Data;
using Schale.Data.GameModel;
using Schale.FlatData;

public static class RaidUnlock {
    public sealed record RequiredStage(long StageId,long ChapterId);
    public sealed record Prerequisite(long StageId,long ChapterId,long AccountLevel,RequiredStage[] Stages);
    static SchaleDataContext Open(string database,bool readOnly=false)=>new(new DbContextOptionsBuilder<SchaleDataContext>().UseSqlite(new SqliteConnectionStringBuilder {DataSource=database,Mode=readOnly?SqliteOpenMode.ReadOnly:SqliteOpenMode.ReadWrite}.ToString()).Options);
    public static void Run(string serverDirectory,string keyFile,long uid,string mode,long? throughStage=null) {
        if(!new[]{"plan","test","apply"}.Contains(mode))throw new ArgumentException("raid-unlock <server-dir> <key-file> <uid> plan|test|apply");
        var server=Path.GetFullPath(serverDirectory);
        var config=JsonSerializer.Deserialize<Config>(File.ReadAllText(Path.Combine(server,"Config/Config.json")))!;
        Config.Instance.ServerConfiguration=config.ServerConfiguration;
        Environment.SetEnvironmentVariable("SHITTIM_EXCELDB_SQLCIPHER_KEY",File.ReadAllText(keyFile).Trim());
        ExcelTableService.DumpedDir=Path.Combine(server,"Resources/Dumped");
        ExcelTableService.ValidateExcelDbKey();
        var excel=new ExcelTableService();SQLitePCL.Batteries_V2.Init();
        var conditions=excel.GetTable<OpenConditionExcelT>();
        var chapters=excel.GetTable<CampaignChapterExcelT>();
        var stages=excel.GetTable<CampaignStageExcelT>();
        if(!excel.IsTableComplete<OpenConditionExcelT>()||!excel.IsTableComplete<CampaignChapterExcelT>()||!excel.IsTableComplete<CampaignStageExcelT>())throw new InvalidDataException("Incomplete prerequisite tables");
        var condition=conditions.Single(x=>x.OpenConditionContentType==OpenConditionContent.Raid);
        if(condition.CampaignStageId!=1041101 || condition.ScenarioModeId!=0)throw new InvalidDataException("Raid prerequisite differs from verified 480345; review before applying");
        if(!stages.Any(x=>x.Id==condition.CampaignStageId))throw new InvalidDataException("Prerequisite stage absent");
        var targetStage=throughStage??condition.CampaignStageId;
        if(targetStage is not (1041101 or 1041103))throw new ArgumentException("Verified target stages: 1041101 (4-1), 1041103 (4-3)");
        var chapter=chapters.Single(x=>x.NormalCampaignStageId.Contains(targetStage));
        var required=new List<RequiredStage>();
        var visited=new HashSet<long>();var visiting=new HashSet<long>();
        void Visit(CampaignChapterExcelT c,bool target) {
            if(visited.Contains(c.Id))return;
            if(!visiting.Add(c.Id))throw new InvalidDataException("Campaign prerequisite cycle");
            foreach(var prior in c.PreChapterId.Where(id=>id!=0))Visit(chapters.Single(x=>x.Id==prior),false);
            var ids=target?c.NormalCampaignStageId.Take(c.NormalCampaignStageId.IndexOf(targetStage)+1):c.NormalCampaignStageId;
            foreach(var id in ids.Where(id=>id!=0))required.Add(new(id,c.Id));
            visiting.Remove(c.Id);visited.Add(c.Id);
        }
        Visit(chapter,true);
        var plan=new Prerequisite(targetStage,chapter.Id,condition.AccountLevel,required.Distinct().ToArray());
        var database=Path.Combine(server,"shittim.sqlite3");
        Console.WriteLine(JsonSerializer.Serialize(new{mode,accountId=uid,plan,scope="Private-server unlock prerequisite only; no raid result, reward or currency changes"}));
        using(var db=Open(database,true)) {
            var a=db.Accounts.Single(x=>x.ServerId==uid);
            if(a.Level<plan.AccountLevel)throw new InvalidOperationException("Account level below required minimum");
            if(db.Raids.Any(x=>x.AccountServerId==uid&&x.RaidState==RaidStatus.Playing))throw new InvalidOperationException("Finish the current raid before preparing prerequisites");
        }
        if(mode=="plan")return;
        var backupDirectory=Path.Combine(server,"Backups","raid-unlock");Directory.CreateDirectory(backupDirectory);
        var backup=ProfileDatabase.Backup(database,backupDirectory);
        if(mode=="test") {
            var unaffected=ProfileDatabase.FullFingerprint(backup);
            var histories=OtherHistories(backup,uid,plan);
            Apply(backup,uid,plan);Verify(backup,uid,plan);
            Apply(backup,uid,plan);Verify(backup,uid,plan);
            if(unaffected!=ProfileDatabase.FullFingerprint(backup)||histories!=OtherHistories(backup,uid,plan))throw new InvalidDataException("Unrelated account state changed");
            Console.WriteLine("PASS: prerequisite inserted, repeated apply has one row, other histories/account/currencies/student inventory unchanged; tested a backup only.");
        } else {
            Apply(database,uid,plan);Verify(database,uid,plan);
            Console.WriteLine("Applied prerequisite. Refresh Campaign_List or relogin. Backup: "+backup);
        }
    }
    static string OtherHistories(string database,long uid,Prerequisite plan) {
        using var db=Open(database,true);
        var stages=plan.Stages.Select(x=>x.StageId).ToArray();
        return JsonSerializer.Serialize(db.CampaignStageHistories.AsNoTracking().Where(x=>x.AccountServerId!=uid||!stages.Contains(x.StageUniqueId)).OrderBy(x=>x.ServerId).ToArray());
    }
    static void Apply(string database,long uid,Prerequisite plan) {
        using var db=Open(database);using var transaction=db.Database.BeginTransaction();
        var account=db.Accounts.Single(x=>x.ServerId==uid);
        foreach(var stage in plan.Stages) {
        var row=db.CampaignStageHistories.SingleOrDefault(x=>x.AccountServerId==uid&&x.StageUniqueId==stage.StageId);
        if(row==null) {
            row=new CampaignStageHistoryDBServer {AccountServerId=uid,StageUniqueId=stage.StageId,ChapterUniqueId=stage.ChapterId};
            db.CampaignStageHistories.Add(row);
        }
        row.ChapterUniqueId=stage.ChapterId;row.IsClearedEver=true;
        // 480345 derives IsClearedEver from ClearTurnRecord > 0 AND
        // FirstClearRewardReceive.HasValue; its JSON IsClearedEver is ignored.
        // Mark prerequisite first-clear rewards consumed without granting parcels.
        if(row.ClearTurnRecord==0)row.ClearTurnRecord=1;
        if(row.LastPlay==default)row.LastPlay=account.GameSettings.ServerDateTime();
        row.FirstClearRewardReceive??=account.GameSettings.ServerDateTime();
        }
        db.SaveChanges();
        foreach(var stage in plan.Stages)if(db.CampaignStageHistories.Count(x=>x.AccountServerId==uid&&x.StageUniqueId==stage.StageId&&x.ClearTurnRecord>0&&x.FirstClearRewardReceive!=null)!=1)throw new InvalidDataException("Prerequisite write validation failed");
        transaction.Commit();
    }
    static void Verify(string database,long uid,Prerequisite plan) {
        using var db=Open(database,true);
        foreach(var stage in plan.Stages) {
            var row=db.CampaignStageHistories.Single(x=>x.AccountServerId==uid&&x.StageUniqueId==stage.StageId);
            if(!row.IsClearedEver||row.ClearTurnRecord<=0||!row.FirstClearRewardReceive.HasValue||row.ChapterUniqueId!=stage.ChapterId)throw new InvalidDataException("Prerequisite verification failed");
        }
    }
}
