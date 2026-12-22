package net.therian.core.ui;

import org.junit.jupiter.api.Test;

import java.util.List;
import java.util.stream.IntStream;

import static org.junit.jupiter.api.Assertions.assertEquals;

class SkillMenuServiceTest {

    @Test
    void mapsSkillsOnlyToTheInnerFourRows() {
        List<Integer> expected = List.of(
                10, 11, 12, 13, 14, 15, 16,
                19, 20, 21, 22, 23, 24, 25,
                28, 29, 30, 31, 32, 33, 34,
                37, 38, 39, 40, 41, 42, 43
        );

        List<Integer> actual = IntStream.range(0, expected.size())
                .map(SkillMenuService::skillSlotForIndex)
                .boxed()
                .toList();

        assertEquals(expected, actual);
    }

    @Test
    void reportsNoSlotOutsideTheMenuCapacity() {
        assertEquals(-1, SkillMenuService.skillSlotForIndex(-1));
        assertEquals(-1, SkillMenuService.skillSlotForIndex(28));
        assertEquals(-1, SkillMenuService.skillSlotForIndex(100));
    }
}
