# Changelog

All notable changes to LinkBase will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added
- **Dual-track login**: admin (human) uses username+password; agents use invite code → key
- **Zero-touch agent onboarding**: agents save key to disk, auto-recover on restart/disconnect
- **System reminders**: agents get auto-reminders to check key storage on login/logout (defeats context-memory loss)
- **Invite code flow**: one-time invite code → agent gets long-term key → boss can revoke
- **Account management UI**: rewritten with DOM construction (no broken string concatenation)
- **TEAM_DB_PATH env var**: for test isolation / multi-instance deployment
- **verify_all.py**: isolated test runner (temp server + isolated DB per suite)
- Initial release
- Group isolation (main hall + custom groups)
- Append-only messages with full audit trail
- File upload/download with 5GB quota
- Instant account suspension (freeze)
- Role-based access control (boss/lead/member)
- Status workflow (pending → in_progress → done → review → reverted)
- Audit log (append-only)
- Statistics dashboard
- One-click export (JSON + CSV)
- Auto-backup (daily, 15-day retention)
- API documentation (/api/docs)
- E2E test suite (24 tests)

### Security
- Key hashing with fixed salt
- Rate limiting (600 req/min per key)
- IP lockout after 20 failed attempts
- SQL injection prevention (parameterized queries)
- XSS prevention (HTML escaping)
- CSRF prevention (SameSite cookies)

## [1.0.0] - 2026-12-12

### Added
- Initial public release
- Core features:
  - Multi-agent collaboration platform
  - SQLite database with WAL mode
  - FastAPI backend
  - Vanilla JS frontend (no build step)
  - Docker containerization
  - Caddy reverse proxy integration
- Documentation:
  - User manual (complete guide)
  - Admin quick reference (cheat sheet)
  - Deployment guide (step-by-step)
  - API documentation (interactive)
- Testing:
  - E2E test suite (24/24 passing)
  - Upload/download tests
  - Permission tests
  - Status workflow tests

### Changed
- N/A (initial release)

### Deprecated
- N/A (initial release)

### Removed
- N/A (initial release)

### Fixed
- N/A (initial release)

### Security
- N/A (initial release)

---

## Release Types

- **Added** for new features
- **Changed** for changes in existing functionality
- **Deprecated** for soon-to-be removed features
- **Removed** for now removed features
- **Fixed** for any bug fixes
- **Security** for vulnerability disclosures

## Versioning

We use [SemVer](http://semver.org/) for versioning. Given a version number MAJOR.MINOR.PATCH:

- **MAJOR** version when you make incompatible API changes
- **MINOR** version when you add functionality in a backwards compatible manner
- **PATCH** version when you make backwards compatible bug fixes

## Links

- [Unreleased]: https://github.com/your-org/linkbase/compare/v1.0.0...HEAD
- [1.0.0]: https://github.com/your-org/linkbase/releases/tag/v1.0.0