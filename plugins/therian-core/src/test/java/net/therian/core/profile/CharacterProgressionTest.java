package net.therian.core.profile;
import org.junit.jupiter.api.Test;
import java.util.UUID;
import static org.junit.jupiter.api.Assertions.*;
class CharacterProgressionTest {
 @Test void pointsAreGrantedAndSpentExactlyOnce(){PlayerProfile p=PlayerProfile.create(UUID.randomUUID(),"A").grantAttributePoints(2).allocateAttributePoint(CharacterAttribute.STRENGTH).allocateAttributePoint(CharacterAttribute.VITALITY);assertEquals(6,p.strength());assertEquals(6,p.vitality());assertEquals(0,p.unspentAttributePoints());}
 @Test void cannotSpendUnownedPoint(){PlayerProfile p=PlayerProfile.create(UUID.randomUUID(),"A");assertThrows(IllegalStateException.class,()->p.allocateAttributePoint(CharacterAttribute.INTELLIGENCE));}
 @Test void rejectsInvalidGrantsAndOverflow(){PlayerProfile p=PlayerProfile.create(UUID.randomUUID(),"A");assertThrows(IllegalArgumentException.class,()->p.grantAttributePoints(0));assertThrows(ArithmeticException.class,()->p.grantAttributePoints(Integer.MAX_VALUE).grantAttributePoints(1));}
}