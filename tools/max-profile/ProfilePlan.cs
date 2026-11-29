using Schale.FlatData;
using Schale.Excel;

public sealed record StudentPlan(long Id,int Star,int Level,int Favor,int Ex,int Public,int Passive,int Extra,Dictionary<int,int> Potential,int WeaponStar,int WeaponLevel,EquipmentPlan[] Equipment,GearPlan? Gear);
public sealed record EquipmentPlan(long Id,int Tier,int Level);
public sealed record GearPlan(long Id,int Tier,int Level);
public sealed record StackPlan(long Id,long Amount,int Tier=1);
public sealed record ProfilePlan(int AccountLevel,StudentPlan[] Students,StackPlan[] Items,StackPlan[] EquipmentItems) {
    public static ProfilePlan Create(ConstCommonExcelT common,List<CharacterExcelT> characters,List<CharacterTranscendenceExcelT> transcendence,List<CharacterWeaponExcelT> weapons,List<CharacterGearExcelT> gears,List<EquipmentExcelT> equipment,List<ItemExcelT> items,int favorMax) {
        var equipmentById=equipment.ToDictionary(x=>x.Id);
        EquipmentPlan MaxEquipment(EquipmentCategory category) {
            var row=equipment.Single(x=>x.EquipmentCategory==category && x.Wear && x.TierInit==1);
            var visited=new HashSet<long>{row.Id};
            while(row.NextTierEquipment!=0) {
                if(!visited.Add(row.NextTierEquipment) || !equipmentById.TryGetValue(row.NextTierEquipment,out var next) || next.EquipmentCategory!=category || next.TierInit<=row.TierInit) throw new InvalidDataException("Broken equipment upgrade chain");
                row=next;
            }
            if(row.MaxLevel<1) throw new InvalidDataException("Invalid equipment level");
            return new(row.Id,checked((int)row.TierInit),row.MaxLevel);
        }
        var students=characters.Select(c=> {
            if(!c.IsPlayableCharacter || c.IsNPC || c.IsDummy || c.ProductionStep!=ProductionStep.Release) throw new InvalidDataException("Non-released character in plan");
            var tr=transcendence.Single(t=>t.CharacterId==c.Id);
            var favor=Math.Min(favorMax,tr.MaxFavorLevel[c.MaxStarGrade-1]);
            var weapon=weapons.Single(w=>w.Id==c.Id);
            var stars=weapon.Unlock.TakeWhile(x=>x).Count();
            if(stars<1 || stars>weapon.MaxLevel.Count) throw new InvalidDataException("Invalid weapon unlocks");
            var gear=gears.Where(g=>g.CharacterId==c.Id && g.OpenFavorLevel<=favor).OrderByDescending(g=>g.Tier).FirstOrDefault();
            return new StudentPlan(c.Id,c.MaxStarGrade,common.CharacterMaxLevel,favor,common.ExSkillLevelMax,common.PublicSkillLevelMax,common.PassiveSkillLevelMax,common.ExtraPassiveSkillLevelMax,
                new(){[(int)PotentialStatBonusRateType.MaxHP]=common.PotentialBonusStatMaxLevelMaxHP,[(int)PotentialStatBonusRateType.AttackPower]=common.PotentialBonusStatMaxLevelAttackPower,[(int)PotentialStatBonusRateType.HealPower]=common.PotentialBonusStatMaxLevelHealPower},
                stars,weapon.MaxLevel[stars-1],c.EquipmentSlot.Select(MaxEquipment).ToArray(),gear==null?null:new(gear.Id,checked((int)gear.Tier),checked((int)gear.MaxLevel)));
        }).ToArray();
        // Expired event tokens and immediate-use parcels are not valid stocked inventory.
        bool Unexpired(string? value)=>string.IsNullOrWhiteSpace(value) || (DateTime.TryParse(value,System.Globalization.CultureInfo.InvariantCulture,System.Globalization.DateTimeStyles.None,out var date) && date>DateTime.UtcNow.AddHours(8));
        // Leave room for battle rewards; full stacks block entry client-side.
        var inventory=items.Where(i=>i.ProductionStep==ProductionStep.Release && !i.ImmediateUse && i.StackableMax>0 && Unexpired(i.ExpirationDateTime)).Select(i=>new StackPlan(i.Id,Math.Min(9999,i.StackableMax))).ToArray();
        var equipmentInventory=equipment.GetItemEquipment().Where(e=>e.StackableMax>0).Select(e=>new StackPlan(e.Id,Math.Min(9999,e.StackableMax),checked((int)e.TierInit))).ToArray();
        if(students.Length==0 || inventory.Length==0) throw new InvalidDataException("Empty profile");
        return new(common.AccountMaxLevel,students,inventory,equipmentInventory);
    }
}
