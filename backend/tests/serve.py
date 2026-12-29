"""Run the backend for the end-to-end tests, with their made-up keys."""

import os

import uvicorn

if __name__ == "__main__":
    config = uvicorn.Config("backend.main:app", port=int(os.environ["BACKEND_PORT"]))
    made_up = dict(os.environ)
    config.load()  # This reads .env, so put the made-up keys back afterwards.
    os.environ.update(made_up)
    uvicorn.Server(config).run()
