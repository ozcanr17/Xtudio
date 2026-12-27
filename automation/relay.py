import asyncio
import itertools
import json
import secrets
import sys
import time

from .browser_host import alive, write_state
from .sockets import accept, connect

IDLE = 90


class Relay:
    def __init__(self, folder, address, owner):
        self.folder, self.address, self.owner = folder, address, owner
        self.browser, self.numbers = None, itertools.count(1)
        self.asked, self.owners, self.clients = {}, {}, set()
        self.quiet = time.monotonic()

    async def ask(self, method, params=None):
        number, answer = next(self.numbers), asyncio.get_running_loop().create_future()
        self.asked[number] = answer
        await self.browser.send(json.dumps({"id": number, "method": method, "params": params or {}}).encode())
        return await answer

    async def serve(self, reader, writer):
        client = await accept(reader, writer, self.path)
        if client is None:
            return
        self.clients.add(client)
        root = ""
        try:
            root = (await self.ask("Target.attachToBrowserTarget"))["result"]["sessionId"]
            self.owners[root] = client, root
            while (raw := await client.receive()) is not None:
                message, number = json.loads(raw), next(self.numbers)
                self.asked[number] = client, message["id"], message.get("sessionId")
                await self.browser.send(json.dumps({**message, "id": number, "sessionId": message.get("sessionId") or root}).encode())
        except (OSError, KeyError, ValueError):
            pass
        finally:
            self.clients.discard(client)
            client.close()
            self.owners = {session: place for session, place in self.owners.items() if place[0] is not client}
            self.quiet = time.monotonic()
            if root:
                await self.ask("Target.detachFromTarget", {"sessionId": root})

    async def listen(self):
        while (raw := await self.browser.receive()) is not None:
            message = json.loads(raw)
            if "id" in message:
                place = self.asked.pop(message["id"], None)
                if isinstance(place, asyncio.Future):
                    if not place.done():
                        place.set_result(message)
                elif place:
                    client, number, session = place
                    self.pass_on(client, {**message, "id": number}, session)
                continue
            parent = message.get("sessionId")
            client, root = self.owners.get(parent, (None, None))
            if client is None:
                continue
            params = message.get("params") or {}
            if message["method"] == "Target.attachedToTarget":
                self.owners[params["sessionId"]] = client, root
            elif message["method"] == "Target.detachedFromTarget":
                self.owners.pop(params.get("sessionId"), None)
            self.pass_on(client, message, None if parent == root else parent)

    @staticmethod
    def pass_on(client, message, session):
        message.pop("sessionId", None)
        if session:
            message["sessionId"] = session
        try:
            client.push(json.dumps(message, ensure_ascii=False).encode())
        except (OSError, RuntimeError):
            client.close()

    async def look(self):
        while self.clients or (alive(self.owner) if self.owner else time.monotonic() - self.quiet < IDLE):
            await asyncio.sleep(1)

    async def run(self):
        self.browser = await connect(self.address)
        self.path = f"/{secrets.token_urlsafe(32)}"
        server = await asyncio.start_server(self.serve, "127.0.0.1", 0)
        port = server.sockets[0].getsockname()[1]
        write_state(self.folder, {"address": self.address, "endpoint": f"ws://127.0.0.1:{port}{self.path}"})
        done, _ = await asyncio.wait({asyncio.create_task(self.listen()), asyncio.create_task(self.look())}, return_when=asyncio.FIRST_COMPLETED)
        for client in [*self.clients]:
            client.close()
        self.browser.close()


def main(folder, address, owner):
    try:
        asyncio.run(Relay(folder, address, int(owner)).run())
    except (OSError, asyncio.IncompleteReadError) as exc:
        write_state(folder, {"address": address, "refused": str(exc) or "closed"})


if __name__ == "__main__":
    main(*sys.argv[1:])
