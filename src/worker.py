"""Cloudflare Python Workers entry point of the reader (see wrangler.jsonc).

Cloudflare imports this module at deploy time and snapshots the result, so what the import does is paid once per deploy.
"""

from workers import WorkerEntrypoint, asgi

from app.reader import app


class Default(WorkerEntrypoint):
    async def fetch(self, request):
        return await asgi.fetch(app, request, self.env, self.ctx)
