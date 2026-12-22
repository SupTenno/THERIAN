package net.therian.core.skills;

/** Captures the final synchronous Bukkit damage-event decision for one skill cast. */
final class SkillDamageResolution {
    private boolean eventObserved;
    private boolean accepted;

    void observe(boolean cancelled, double finalDamage) {
        eventObserved = true;
        accepted = !cancelled && Double.isFinite(finalDamage) && finalDamage > 0.0;
    }

    boolean accepted() {
        return eventObserved && accepted;
    }
}
