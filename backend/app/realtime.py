import asyncio
from dataclasses import dataclass, field

from fastapi import WebSocket


@dataclass
class Client:
    socket: WebSocket
    user_id: str
    role: str
    agent_id: str | None = None


@dataclass
class Hub:
    loop: asyncio.AbstractEventLoop | None = None
    clients: dict[int, Client] = field(default_factory=dict)

    def set_loop(self, loop: asyncio.AbstractEventLoop) -> None:
        self.loop = loop

    def add(self, client: Client) -> None:
        self.clients[id(client)] = client

    def remove(self, client: Client) -> None:
        self.clients.pop(id(client), None)

    def publish(self, event: dict) -> None:
        if self.loop is None:
            return
        asyncio.run_coroutine_threadsafe(self.broadcast(event), self.loop)

    async def broadcast(self, event: dict) -> None:
        dead: list[int] = []
        for key, client in list(self.clients.items()):
            if not _visible(client, event):
                continue
            try:
                await client.socket.send_json(event)
            except Exception:
                dead.append(key)
        for key in dead:
            self.clients.pop(key, None)


def _visible(client: Client, event: dict) -> bool:
    event_type = event.get("type", "")
    if event_type == "notification.created":
        return event.get("user_id") == client.user_id
    if event_type.startswith("order."):
        if client.role == "admin":
            return True
        return client.role == "agent" and event.get("assigned_agent_id") == client.agent_id
    return False


hub = Hub()
