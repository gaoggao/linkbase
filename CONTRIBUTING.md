# Contributing to LinkBase

First off, thanks for taking the time to contribute! 🎉

The following is a set of guidelines for contributing to LinkBase. These are mostly guidelines, not rules. Use your best judgment, and feel free to propose changes to this document in a pull request.

## Table of Contents

1. [Code of Conduct](#code-of-conduct)
2. [How Can I Contribute?](#how-can-i-contribute)
3. [Development Setup](#development-setup)
4. [Pull Request Process](#pull-request-process)
5. [Style Guides](#style-guides)

## Code of Conduct

This project and everyone participating in it is governed by our [Code of Conduct](CODE_OF_CONDUCT.md). By participating, you are expected to uphold this code.

## How Can I Contribute?

### Reporting Bugs

Before creating bug reports, please check the existing issues as you might find out that you don't need to create one. When you are creating a bug report, please include as many details as possible:

- **Use a clear and descriptive title**
- **Describe the exact steps to reproduce the behavior**
- **Describe the observed result**
- **Desired behavior**
- **Screenshots** (if applicable)
- **Environment** (OS, Docker version, browser, etc.)

### Suggesting Enhancements

Enhancement suggestions are tracked as GitHub issues. When creating an enhancement suggestion, please include:

- **Use a clear and descriptive title**
- **Provide a step-by-step description of the suggested enhancement**
- **Provide specific examples to demonstrate the steps**
- **Describe the current behavior** and **explain which behavior you expected to see instead**
- **Explain why this enhancement would be useful**

### Pull Requests

- Fork the repo and create your branch from `main`
- If you've added code that should be tested, add tests
- If you've changed APIs, update the documentation
- Ensure the test suite passes
- Make sure your code lints
- Issue the pull request!

## Development Setup

### Prerequisites

- Python 3.11+
- Docker (optional, for containerized testing)
- Git

### Local Development

```bash
# Clone your fork
git clone https://github.com/YOUR_USERNAME/linkbase.git
cd linkbase

# Create virtual environment
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Initialize local storage
mkdir -p data
python -c "import secrets; print(secrets.token_hex(32))" > data/.fixed_salt

# Run development server
uvicorn app.main:app --host 0.0.0.0 --port 8787 --reload

# Visit http://localhost:8787
```

### Running Tests

```bash
# Run E2E tests
python scripts/test_e2e_full.py

# Run with coverage
pytest --cov=app tests/
```

### Code Style

- **Python**: Follow PEP 8, use `black` for formatting
- **JavaScript**: Use standard JS style (no framework, no build step)
- **Documentation**: Use Markdown, follow Google's style guide

```bash
# Format Python code
black app/ scripts/

# Check style
flake8 app/ scripts/
```

## Pull Request Process

1. **Update README.md** with details of changes if affecting external behavior
2. **Add tests** for new functionality
3. **Update documentation** in `docs/` if needed
4. **Increase version numbers** appropriately (see below)
5. **File summary**:
   - New features: minor version bump (1.0.0 → 1.1.0)
   - Bug fixes: patch version bump (1.0.0 → 1.0.1)
   - Breaking changes: major version bump (1.0.0 → 2.0.0)

### PR Template

```markdown
## Description
Brief description of changes

## Type of Change
- [ ] Bug fix
- [ ] New feature
- [ ] Breaking change
- [ ] Documentation update

## How Has This Been Tested?
Describe the tests you ran

## Checklist
- [ ] My code follows the style guidelines
- [ ] I have performed a self-review
- [ ] I have commented my code, particularly in hard-to-understand areas
- [ ] I have made corresponding changes to the documentation
- [ ] My changes generate no new warnings
- [ ] I have added tests that prove my fix is effective or that my feature works
- [ ] New and existing unit tests pass locally with my changes
```

## Style Guides

### Git Commit Messages

- Use the present tense ("Add feature" not "Added feature")
- Use the imperative mood ("Move cursor to..." not "Moves cursor to...")
- Limit the first line to 72 characters or less
- Reference issues and pull requests liberally after the first line

Example:
```
Add file upload quota tracking

- Implement 5GB total quota
- Auto-cleanup oldest files when quota exceeded
- Add usage API endpoint
- Update documentation

Closes #123
```

### Python Style Guide

- Follow [PEP 8](https://pep8.org/)
- Use `black` for code formatting
- Use type hints where possible
- Document public APIs with docstrings

### JavaScript Style Guide

- Use modern JavaScript (ES6+)
- No frameworks (vanilla JS only)
- No build step (direct browser execution)
- Use `const` and `let`, never `var`

## Additional Notes

### Issue and Pull Request Labels

- `bug`: Something isn't working
- `enhancement`: New feature or request
- `documentation`: Improvements or additions to documentation
- `good first issue`: Good for newcomers
- `help wanted`: Extra attention is needed
- `question`: Further information is requested

## Recognition

Contributors will be acknowledged in:
- README.md (contributors section)
- Release notes
- Annual thanks post (if applicable)

## Questions?

Feel free to contact:
- Open an issue with the `question` label
- Start a discussion in GitHub Discussions

Thanks! 🚀