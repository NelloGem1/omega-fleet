"""Fail-closed configuration for OMEGA Wallet payment providers.

This module deliberately does not create payments. It reports whether a provider
has the configuration prerequisites to be considered for a later activation.
Merchant approval is an explicit operator-supplied flag, never inferred from keys.
"""
import os

PROVIDERS = ("paymongo", "maya", "xendit")


def provider_status(name, environ=None):
    """Return safe, non-secret readiness metadata for one provider."""
    env = os.environ if environ is None else environ
    name = (name or "").strip().lower()
    if name not in PROVIDERS:
        raise ValueError("unknown payment provider")

    prefix = "OMEGA_" + name.upper()
    approval = env.get(prefix + "_MERCHANT_APPROVED", "").strip().lower() in (
        "1", "true", "yes", "on"
    )
    required_credentials = {
        "paymongo": ("PAYMONGO_SECRET_KEY", "PAYMONGO_WEBHOOK_SECRET"),
        "maya": ("MAYA_PUBLIC_KEY", "MAYA_WEBHOOK_KEY1"),
        "xendit": ("XENDIT_SECRET_KEY", "XENDIT_CALLBACK_TOKEN"),
    }[name]
    missing = [
        key for key in required_credentials
        if not env.get("OMEGA_" + key, "").strip()
    ]
    global_live = env.get("OMEGA_LIVE_PAYMENTS", "").strip().lower() in (
        "1", "true", "yes", "on"
    )
    ready = bool(global_live and approval and not missing)
    return {
        "name": name,
        "enabled": False,
        "live_switch": global_live,
        "merchant_approved": approval,
        "credentials_configured": not missing,
        "missing_configuration": missing,
        "ready_for_operator_review": ready,
        "status": "DISABLED" if not ready else "READY_FOR_REVIEW",
        "note": (
            "Payment creation remains disabled in this build. Readiness is not "
            "provider verification or permission to accept live money."
        ),
    }


def all_provider_status(environ=None):
    return {name: provider_status(name, environ) for name in PROVIDERS}
