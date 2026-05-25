"""
External Integration Layer — Adapter Pattern.

Provides a unified interface for calling external APIs (SIS, HRM, SMS, CRM).
All adapters default to mock mode; switch to real adapters via environment variables.

Architecture:
    base.py          — shared Protocol interfaces and dataclasses
    cache.py         — Redis TTL wrapper for integration responses
    factory.py       — AdapterFactory: selects mock vs real adapter
    service.py       — ExternalIntegrationService: orchestrates all adapters
    sis/             — Student Information System adapter
    hrm/             — Human Resource Management adapter
    sms/             — Student Management System adapter
    mock_data/       — Seed-aligned JSON fixtures (matches scripts/seed_data.py)
"""
