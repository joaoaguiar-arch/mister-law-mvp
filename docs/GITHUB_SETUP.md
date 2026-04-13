# GitHub Production Setup

This document defines the global-ready setup for Mister Law.

## 1) Authenticate GitHub CLI

```powershell
gh auth login --hostname github.com --git-protocol https --web
gh auth status
```

## 2) Create and Connect Remote Repository

From project root:

```powershell
git init
git branch -M main
git add .
git commit -m "chore: bootstrap global GitHub foundation"
gh repo create mister-law-pdf-pipeline --private --source . --remote origin --push
```

Replace `--private` with `--public` if you want public distribution.

## 3) Enable Core Protections

- Require PR reviews (at least 1).
- Require status checks:
  - `quality (3.10)`
  - `quality (3.11)`
  - `quality (3.12)`
- Require conversation resolution.
- Disallow force pushes and branch deletion.
- Enforce CODEOWNERS review.

Automate branch protection:

```powershell
.\scripts\github\set_branch_protection.ps1 -Repo "<owner>/<repo>" -Branch "main"
```

## 4) Recommended Repository Settings

- Enable:
  - Dependabot alerts
  - Dependabot security updates
  - Secret scanning
  - Push protection
  - Code scanning alerts
- Protect `main` and keep `develop` as integration branch.
- Use issue labels by agent and priority:
  - `agent:*`
  - `priority:p0|p1|p2`
  - `type:*`
  - `status:*`

## 5) Publishing Strategy

- Tag releases with `v*` (for example `v0.1.0`).
- `release.yml` builds and attaches distributables automatically.
- Keep release notes focused on:
  - extraction quality,
  - legal analytics,
  - editorial improvements,
  - growth outcomes.
