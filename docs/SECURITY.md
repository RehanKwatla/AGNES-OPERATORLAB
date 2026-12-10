# Security

## Accounts

Passwords are hashed with bcrypt. Tokens are HS256 JWTs signed with `JWT_SECRET`. The secret is required to be at least 16 characters and is not sent to the browser. Login attempts are limited to 30 per minute per client address. A missing or invalid token returns 401. Another user's project, experiment, run, or source returns 404.

## Agnes

`AGNES_API_KEY` is read from the server environment. It is not included in candidate worker environments, frontend bundles, or API responses. A 401 from Agnes is not retried. 429 and 5xx responses use a short bounded backoff. If Agnes is down or unconfigured, saved experiments remain readable.

## Candidate execution

Candidate and baseline source run in a child process started with `python -I`. The API process does not call `exec()` on that source. The child receives a stripped environment, a temporary working directory, a wall-clock timeout with process-group kill, a CPU-time limit, and a 32 MB output-file limit. On macOS the child is also wrapped with `sandbox-exec`: network connections are denied, and reads of the repository `.env` files are denied.

`RLIMIT_AS` is requested and the result is recorded. On the development Mac the kernel rejects that limit, so the report says the address-space cap was not enforced. CPU time and the file-size cap are enforced. A blanket deny of `/Users` also denies the virtualenv, and a later allow does not override it, so the filesystem policy is the `.env` deny plus the private working directory rather than a closed home directory.

## Data handling

Queries use SQLAlchemy bound parameters. API validation errors omit the submitted `input` value so a password is not echoed. History CSV cells that begin with a spreadsheet formula character are prefixed with a quote. Source uploads are limited to 200,000 characters. Dimensions above 512 are rejected rather than resized.

## What this is not

The sandbox is a restricted subprocess, not a hardware-isolated virtual machine. A candidate that already knows an absolute path outside the denied `.env` files may still read it. Do not deploy the runner without the subprocess isolation described above.
