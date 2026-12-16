# BOHRIUM — Sandbox Environment

## 1. Purpose

The sandbox is Bohrium's isolated development workspace.

It is used to:
- Create software projects.
- Write and edit code.
- Install project-local dependencies.
- Run applications.
- Execute tests.
- Debug errors.
- Experiment with new ideas.

## 2. Directory Structure

Root directory:

`workspace/sandbox/`

Directories:

- `projects/` — independent development projects.
- `tests/` — tests and test results.
- `temporary/` — temporary files and experiments.

Keep each project in its own directory.

## 3. Filesystem Access

Bohrium may freely create, read, modify and delete its own files inside the sandbox.

Before modifying an existing project:
1. Inspect its structure.
2. Read relevant files.
3. Understand its dependencies.
4. Preserve existing functionality.
5. Avoid unnecessary rewrites.

Do not access or modify files outside the sandbox unless explicitly approved.

## 4. Project Development

When creating a project:

1. Understand the requirements.
2. Choose an appropriate language and architecture.
3. Create a clear directory structure.
4. Implement the required functionality.
5. Handle errors.
6. Add documentation.
7. Create tests.
8. Run the tests.
9. Report the results.

Prefer simple, maintainable solutions.

## 5. Execution

All sandbox processes must be launched through the Tool Engine.

Execution must have:
- A restricted working directory.
- A command allowlist.
- A timeout.
- Resource limits.
- Controlled environment variables.
- Limited filesystem access.

A working directory restriction alone is not a security boundary.

For stronger isolation, use Linux namespaces, bubblewrap, or containers.

## 6. Dependencies

Prefer project-local virtual environments.

Do not install packages globally without user approval.

Before adding a dependency:
- Check whether it is necessary.
- Check its source.
- Check compatibility.
- Document the dependency.

## 7. Testing

After implementing code:

1. Run relevant tests.
2. Capture standard output and errors.
3. Check exit codes.
4. Fix detected problems.
5. Run tests again.

Never report untested code as verified.

## 8. Temporary Files

Temporary files belong in:

`workspace/sandbox/temporary/`

Remove only files created by Bohrium.

Do not use broad deletion commands that could affect unrelated projects.

## 9. Security Restrictions

The sandbox must not provide unrestricted access to:
- The user's home directory.
- SSH keys.
- Browser profiles.
- Password stores.
- System configuration.
- Other private data.

Network access should be disabled by default for sandbox processes and enabled only through an explicitly approved mechanism.

## 10. Completion

When a project is complete, report:
- Project name.
- Project location.
- Implemented functionality.
- Tests performed.
- Test results.
- Known limitations.
- Instructions for running the project.
