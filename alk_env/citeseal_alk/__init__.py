"""CiteSeal claim desk: an ALK-compatible claim verification environment.

The package reuses the 112 labelled claims, the deterministic verifier and the receipt
binding of the CiteSeal repository (the parent folder of alk_env/) and wraps them as a
small Agent Learning Kit harness world with three task tiers (easy, medium, hard), a
cheat-resistant reward grader and scripted baseline agents.
"""

__all__ = ["core", "variants", "grader", "agents", "runner"]
