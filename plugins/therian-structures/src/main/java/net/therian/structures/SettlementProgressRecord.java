package net.therian.structures;

import java.util.UUID;
import java.util.regex.Pattern;

/** Validated checkpoint metadata for an interrupted settlement placement. */
record SettlementProgressRecord(
        String planHash,
        UUID worldId,
        int nextBuilding,
        int nextRoad,
        boolean complete,
        boolean buildingInProgress
) {
    private static final Pattern SHA256 = Pattern.compile("[a-f0-9]{64}");

    static boolean requireBuildingInProgress(org.bukkit.configuration.file.YamlConfiguration yaml) {
        if (yaml == null || !yaml.contains("building_in_progress")
                || !yaml.isBoolean("building_in_progress")) {
            throw new IllegalStateException(
                    "Файл settlement-progress.yml не содержит обязательный boolean building_in_progress. "
                            + "Автоматическое продолжение запрещено.");
        }
        return yaml.getBoolean("building_in_progress");
    }

    static SettlementProgressRecord validate(
            String planHash, String worldId, int nextBuilding, int nextRoad,
            boolean complete, boolean buildingInProgress
    ) {
        if (planHash == null || !SHA256.matcher(planHash).matches()) {
            throw new IllegalArgumentException("Некорректный SHA-256 в файле прогресса поселения.");
        }
        if (worldId == null || worldId.isBlank()) {
            throw new IllegalArgumentException("В файле прогресса отсутствует UUID мира.");
        }
        final UUID parsedWorldId;
        try {
            parsedWorldId = UUID.fromString(worldId);
            if (!parsedWorldId.toString().equalsIgnoreCase(worldId)) {
                throw new IllegalArgumentException("UUID мира должен быть записан в каноническом формате.");
            }
        } catch (IllegalArgumentException exception) {
            throw new IllegalArgumentException("Некорректный UUID мира в файле прогресса поселения.", exception);
        }
        if (nextBuilding < 0 || nextRoad < 0) {
            throw new IllegalArgumentException("Индексы прогресса поселения не могут быть отрицательными.");
        }
        if (complete && buildingInProgress) {
            throw new IllegalArgumentException("Завершённый checkpoint не может содержать building_in_progress=true.");
        }
        return new SettlementProgressRecord(
                planHash, parsedWorldId, nextBuilding, nextRoad, complete, buildingInProgress);
    }

    static void validateForPlan(
            int nextBuilding, int nextRoad, boolean complete, boolean buildingInProgress,
            int buildingCount, int roadCount
    ) {
        if (buildingCount < 0 || roadCount < 0 || nextBuilding < 0 || nextRoad < 0
                || nextBuilding > buildingCount || nextRoad > roadCount) {
            throw new IllegalStateException("Checkpoint progress indexes are outside the current plan.");
        }
        if (buildingInProgress && (nextBuilding >= buildingCount || nextRoad != 0)) {
            throw new IllegalStateException("Building-in-progress checkpoint is inconsistent with the plan.");
        }
        if (nextRoad > 0 && nextBuilding != buildingCount) {
            throw new IllegalStateException("Road progress cannot advance before all buildings are placed.");
        }
        if (complete && (nextBuilding != buildingCount || nextRoad != roadCount || buildingInProgress)) {
            throw new IllegalStateException("Completed checkpoint indexes do not match the plan.");
        }
    }
}
