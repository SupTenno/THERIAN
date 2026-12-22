# Skill target policy

**Status:** conservative PvE prototype contract. This is not the final faction, PvP or territory system.

## Current allowed target

The current offensive skills may damage only ordinary hostile mobs (`org.bukkit.entity.Monster`).

The following are deliberately excluded:
- players: PvP rules are not implemented;
- NPCs marked with Bukkit metadata key `NPC` (including the common Citizens convention);
- tameable entities whose `isTamed()` flag is true, including player pets and THERIAN summons;
- entities with `isInvulnerable()`;
- entities carrying the persistent-data marker `therian:protected` with a BYTE value;
- neutral mobs and any entity that cannot be classified safely.

The ray trace stops at the first living entity. A disallowed entity therefore blocks the skill instead of allowing the ray to pass through it and hit something behind it.

## Protected regions and other plugins

THERIAN Core does not implement a second region/claim system and does not add a hard dependency on WorldGuard or another protection plugin.

A region, claim, faction or event plugin must cancel the normal Bukkit `EntityDamageByEntityEvent` when skill damage is forbidden in that location. THERIAN observes the resolved damage event and starts the skill cooldown only when the event was observed, was not cancelled and has positive final damage.

Plugins that manage protected entities without making them invulnerable can mark them using the persistent-data key `therian:protected` (BYTE). This marker is an explicit interoperability contract; it is not inferred from display names or lore.

## Deliberate limitations

- PvP remains disabled for these skills until a separate PvP policy is approved.
- Neutral wildlife is not attackable by this prototype.
- NPC identification via metadata is a compatibility fallback, not a universal NPC standard. A future NPC adapter should use an explicit integration contract.
- This policy does not decide faction hostility, duel consent, sanctuary ownership or siege rules.
- A future combat policy may allow different target categories per skill, but must be backed by tests and the same protection-event path.

## Acceptance checks

1. A hostile mob can be hit when no protection listener cancels the event.
2. A player, NPC, tameable pet/summon, neutral mob or protected marker cannot be targeted.
3. A disallowed living entity in front of a hostile mob blocks the ray; the skill does not shoot through it.
4. A region plugin cancelling the damage event prevents damage and does not consume cooldown.
5. A target that is invulnerable or protected by PDC is rejected before damage is attempted.
6. Tests cover each category and the cancelled-damage cooldown behavior before this becomes production combat.
