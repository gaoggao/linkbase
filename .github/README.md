# LinkBase CI/CD

This directory contains GitHub Actions workflows for automated testing and deployment.

## Workflows

### CI (Continuous Integration)

**File**: `.github/workflows/ci.yml`

**Trigger**: 
- Push to `main` branch
- Pull requests to `main` branch

**Steps**:
1. Checkout code
2. Set up Python 3.11
3. Install dependencies
4. Initialize storage (create `.fixed_salt`)
5. Run E2E tests
6. Upload test results (artifacts)

**Artifacts**:
- `test-results`: Contains `team.db` and `logs/` for debugging

## Usage

The CI workflow runs automatically on every push and pull request. You can view the results in the "Actions" tab of the repository.

## Local Testing

To run tests locally:

```bash
# Initialize storage
mkdir -p data
python -c "import secrets; print(secrets.token_hex(32))" > data/.fixed_salt

# Run tests
python scripts/test_e2e_full.py
```

## Troubleshooting

If CI fails:

1. Check the "Actions" tab for error messages
2. Download the `test-results` artifact for debugging
3. Run tests locally to reproduce the issue
4. Check the [CONTRIBUTING.md](../CONTRIBUTING.md) guide

## Future Workflows

Planned additions:

- **Release**: Auto-build and publish Docker images
- **Deploy**: Auto-deploy to staging/production
- **Security**: Dependency scanning, security audits
- **Performance**: Load testing, benchmarking