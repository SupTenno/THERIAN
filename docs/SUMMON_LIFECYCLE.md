# Summon lifecycle

**Current scope:** one temporary wolf companion per player. This is a prototype contract, not the final pet, mount or party-companion system.

## Ownership and limits

- A player may have at most one active THERIAN summon.
- A successful replacement is spawned and configured before the previous summon is removed. If creation/configuration fails, the previous summon remains registered.
- The registry removes a summon by entity identity, so a delayed death event from an old replaced summon cannot remove the owner's current summon.
- The current wolf is non-persistent and has a 30-second lifetime.

## Cleanup triggers

The active summon is removed when:
- the summon dies;
- its owner dies;
- its owner disconnects;
- its owner changes world;
- its lifetime expires;
- THERIAN Core shuts down.

## Current limitations

- No persistent summon restoration after restart is intended.
- No party sharing, stable/pet inventory, mount behavior or cross-world summon transfer is implemented.
- The owner must be online and in the same world for the summon to remain active; a world change removes it rather than teleporting it.
- Paper runtime tests for owner death, world change, logout and plugin disable are still required.

## Acceptance checks

1. Repeated summon never leaves two registered active companions for one owner.
2. A failed replacement does not remove the previous active summon.
3. Death of an old replaced entity cannot clear the new summon.
4. Summon death, owner death, quit, world change, expiry and plugin disable all clear the owner entry and remove the entity.
5. Cleanup does not remove another player's summon.
