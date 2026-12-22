package net.therian.core.profile;
import java.util.*;
/** Immutable RPG profile persisted independently from Bukkit player objects. */
public record PlayerProfile(UUID playerId,String playerName,int level,long experience,int strength,int vitality,int agility,int intelligence,int unspentAttributePoints,Set<String> learnedSkills,Map<String,Integer> weaponMastery) {
 public static final int MAX_LEVEL=100;
 public PlayerProfile(UUID id,String name,int level,long xp,int str,int vit,int agi,int intel,Set<String> skills,Map<String,Integer> mastery){this(id,name,level,xp,str,vit,agi,intel,0,skills,mastery);}
 public PlayerProfile(UUID id,String name,int level,long xp,int str,int vit,int agi,int intel){this(id,name,level,xp,str,vit,agi,intel,0,Set.of(),Map.of());}
 public PlayerProfile {
  if(playerId==null)throw new IllegalArgumentException("playerId cannot be null");
  if(playerName==null||playerName.isBlank())throw new IllegalArgumentException("playerName cannot be blank");
  if(level<1||level>MAX_LEVEL)throw new IllegalArgumentException("Invalid level");
  if(experience<0||(level==MAX_LEVEL&&experience!=0)||(level<MAX_LEVEL&&experience>=experienceToNextLevel(level)))throw new IllegalArgumentException("Invalid experience");
  if(strength<0||vitality<0||agility<0||intelligence<0||unspentAttributePoints<0)throw new IllegalArgumentException("Stats and points cannot be negative");
  learnedSkills=Set.copyOf(learnedSkills); weaponMastery=Map.copyOf(weaponMastery);
  for(String id:learnedSkills)if(id==null||!isNamespacedId(id))throw new IllegalArgumentException("Invalid learned skill ID: "+id);
  for(var e:weaponMastery.entrySet())if(e.getKey()==null||!isNamespacedId(e.getKey())||e.getValue()==null||e.getValue()<0||e.getValue()>100)throw new IllegalArgumentException("Invalid weapon mastery entry");
 }
 public static PlayerProfile create(UUID id,String name){return new PlayerProfile(id,name,1,0,5,5,5,5,0,Set.of(),Map.of());}
 public PlayerProfile withName(String name){return copy(name,level,experience,strength,vitality,agility,intelligence,unspentAttributePoints,learnedSkills,weaponMastery);}
 public PlayerProfile grantAttributePoints(int amount){if(amount<=0)throw new IllegalArgumentException("Attribute point amount must be positive");return copy(playerName,level,experience,strength,vitality,agility,intelligence,Math.addExact(unspentAttributePoints,amount),learnedSkills,weaponMastery);}
 public PlayerProfile allocateAttributePoint(CharacterAttribute attribute){
  if(attribute==null)throw new IllegalArgumentException("attribute cannot be null");
  if(unspentAttributePoints==0)throw new IllegalStateException("No unspent attribute points");
  int str=strength,vit=vitality,agi=agility,intel=intelligence;
  switch(attribute){case STRENGTH->str=Math.addExact(str,1);case VITALITY->vit=Math.addExact(vit,1);case AGILITY->agi=Math.addExact(agi,1);case INTELLIGENCE->intel=Math.addExact(intel,1);}
  return copy(playerName,level,experience,str,vit,agi,intel,unspentAttributePoints-1,learnedSkills,weaponMastery);
 }
 public PlayerProfile learnSkill(String id){if(id==null||!isNamespacedId(id))throw new IllegalArgumentException("Invalid skill ID");if(learnedSkills.contains(id))throw new IllegalStateException("Skill already learned: "+id);Set<String> s=new HashSet<>(learnedSkills);s.add(id);return copy(playerName,level,experience,strength,vitality,agility,intelligence,unspentAttributePoints,s,weaponMastery);}
 public PlayerProfile addWeaponMastery(String id,int amount){if(id==null||!isNamespacedId(id)||amount<0)throw new IllegalArgumentException("Invalid weapon mastery update");Map<String,Integer> m=new HashMap<>(weaponMastery);m.put(id,(int)Math.min(100L,(long)m.getOrDefault(id,0)+amount));return copy(playerName,level,experience,strength,vitality,agility,intelligence,unspentAttributePoints,learnedSkills,m);}
 public PlayerProfile addExperience(long amount){if(amount<0)throw new IllegalArgumentException("experience amount cannot be negative");if(amount==0||level==MAX_LEVEL)return this;long remaining=Math.addExact(experience,amount);int next=level;while(next<MAX_LEVEL){long req=experienceToNextLevel(next);if(remaining<req)break;remaining-=req;next++;}if(next==MAX_LEVEL)remaining=0;return copy(playerName,next,remaining,strength,vitality,agility,intelligence,unspentAttributePoints,learnedSkills,weaponMastery);}
 public static long experienceToNextLevel(int level){if(level<1||level>=MAX_LEVEL)throw new IllegalArgumentException("Invalid current level");return 100L+(long)(level-1)*50L;}
 public long experienceRequiredForNextLevel(){return level==MAX_LEVEL?0:experienceToNextLevel(level);}
 private PlayerProfile copy(String name,int lvl,long xp,int str,int vit,int agi,int intel,int points,Set<String> skills,Map<String,Integer> mastery){return new PlayerProfile(playerId,name,lvl,xp,str,vit,agi,intel,points,skills,mastery);}
 private static boolean isNamespacedId(String s){return s.matches("[a-z0-9_.-]+:[a-z0-9_./-]+");}
}