This is a fork of sr.ht by SirCmpwn from when it was just an image host and not a forge

Private file hosting with python/nginx

## Differences from upstream

* At this point it's pretty much a rewrite of everything, tailwind + htmx used across the board

## Running the site

Quick overview:
**Clone the repository**

Find a place you want the code to live.

    $ git clone git://github.com/optimumtact/sr.ht.git
    $ cd sr.ht

## Deployment
This has a working docker-compose file, just install docker and docker-compose

Then copy the example env file and adjust for your needs

    cp env.dev.example .env
    nano .env
    
Soft link the production docker-compose to docker-compose.yml
    ln -s docker-compose-prod.yml docker-compose.yml

Then start the project with compose
    docker-compose up -d

then you can browse to localhost:5000 (by default) to access it

a production deployment shoudl configure various options, but i dont have time to document them

## Dev deployment
This is setup to run out of the box on localhost:5000 using the sample env file and the docker dev template.

You can run 
```bash
make build
make dev
```
to spin the project up mounted into a dev container for easy editing.

## Dependency lockfiles

This repository uses two separate uv projects/lockfiles:

- `uv.lock` at the repository root controls the main application/runtime dependencies.
- `models/uv.lock` controls dependencies used only by the Docker `models-builder` stage when pre-downloading AI models.

This separation prevents routine app dependency updates from forcing model dependency resolution during Docker builds.

To update the main app lockfile:

```bash
uv lock --upgrade
```

To update the models-builder lockfile:

```bash
uv lock --project models
```

If you change model-only dependencies in `models/pyproject.toml`, regenerate `models/uv.lock` with the command above.

## Frontend assets

Styles are compiled with the Tailwind CLI during the static build.

- Source stylesheet: `styles/main.css`
- Tailwind config: `tailwind.config.js`
- Output file: `static/main.css`

For local development, build static assets with:

```bash
make
```

The Makefile automatically downloads the Tailwind standalone binary to
`bin/tailwindcss` (if it is not already present) and then compiles CSS.

To force a clean rebuild:

```bash
make clean && make
```

For container builds, the Docker builder stage also installs Tailwind CLI and
runs the static build as part of image creation.



** About the production deployment **

The compose file for prod uses hivemind for process management, so it obeys the procfile standard, both gunicorn and nginx run in a single container as the application was originally intended for a nginx + wsgi hosting and needs to share a storage folder

https://github.com/DarthSim/hivemind

## Bootstrapping initial user
If you visit the site and there are no users in the user table it will send you on a setup flow for an admin user, the app secret key is required to complete this flow, to prevent driveby users creating the first user

## Task management
The application uses a task management system for background job processing. Tasks are managed through the `manage.py` script.

To run tasks:

    python manage.py task run

This will start the task worker that processes queued background jobs. Tasks are typically used for operations that don't need to complete immediately, such as file processing, cleanup operations, and other asynchronous work.

## Customization

You can customize the appearance of the site with template overrides. Create a
directory called `overrides` and copy templates from the `templates` directory
into `overrides`. Modify them as you see fit, they will be used instead of the
version from `templates`.

Although I don't know why you would do this when you can just modify source
