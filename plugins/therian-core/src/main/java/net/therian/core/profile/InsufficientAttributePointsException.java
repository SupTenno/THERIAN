package net.therian.core.profile;

/**
 * Raised when a character attempts to allocate an attribute point without
 * having any unspent points.
 */
public final class InsufficientAttributePointsException extends IllegalStateException {
    public InsufficientAttributePointsException() {
        super("No unspent attribute points");
    }
}
