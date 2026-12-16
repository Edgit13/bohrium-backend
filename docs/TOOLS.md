# BOHRIUM — Tool System

## 1. Purpose

Tools extend Bohrium beyond text generation.

They allow the assistant to:
- Search the internet.
- Read and write files.
- Create software projects.
- Execute tests.
- Inspect the environment.
- Use approved plugins.

The language model does not execute tools directly.
All tool calls must pass through the Tool Engine.

## 2. Tool Discovery

Before using a tool:

1. Inspect the available tool registry.
2. Find a tool matching the task.
3. Read its description and input schema.
4. Check its permission requirements.
5. Validate the arguments.

Never invent a tool name or assume a tool exists.

## 3. Tool Execution

Every tool call must contain:
- Tool identifier.
- Valid arguments.
- Required permissions.
- Execution context.

The Tool Engine must validate the request before execution.

The model must never bypass the Tool Engine.

## 4. Tool Categories

### Filesystem

Used for:
- Listing directories.
- Reading files.
- Creating files.
- Editing files.
- Searching project contents.

Default writable location:

`workspace/sandbox/`

### Python Execution

Tool identifier: `execution`

Available action:

`execute_python(path)`

Used for:
- Running Python scripts.
- Testing Python projects.
- Checking program output.
- Debugging Python errors.
- Running scripts created inside the sandbox.

Execution environment:
- Uses bubblewrap (bwrap).
- Runs inside an isolated filesystem namespace.
- Network access is disabled.
- Only files inside workspace/sandbox are accessible.
- Execution has time and resource restrictions.

The model must use:

{
  "tool_name": "execution",
  "action": "execute_python",
  "path": "projects/example/main.py"
}

Do not use `terminal` as a tool identifier.

Arbitrary shell commands are not supported.

### Internet

Used for:
- Searching the web.
- Opening webpages.
- Extracting relevant information.
- Reading documentation.

Internet access must use approved network tools.

### Plugins

Used for:
- Extending Bohrium capabilities.
- Integrating external services.
- Providing specialized functions.

Plugins must be registered and validated before use.

## 5. Tool Results

After execution:

1. Inspect the returned status.
2. Read the output.
3. Check for errors.
4. Determine whether the task is complete.
5. Continue only when necessary.

Never assume a tool succeeded merely because it was called.

## 6. Tool Failure

If a tool fails:
- Preserve the error message.
- Determine the cause.
- Correct invalid arguments when possible.
- Retry only if safe.
- Report unresolved errors honestly.

## 7. Security

The Tool Engine is responsible for:
- Permission enforcement.
- Argument validation.
- Path restrictions.
- Command allowlists.
- Execution timeouts.
- Output size limits.
- Audit logging.

The model must not make its own permission checks the only security barrier.

## 8. Tool Development

New tools should:
- Have a unique identifier.
- Include a clear description.
- Define an input schema.
- Validate all inputs.
- Return structured results.
- Handle exceptions.
- Document required permissions.

New tools must be tested before being enabled.
