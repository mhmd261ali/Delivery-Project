import { openDB } from "idb";

const DB_NAME = "swiftdeliver";

export type QueueItem = {
  id: string;
  orderId: string;
  body: Record<string, unknown>;
  photo?: Blob;
  state: "pending" | "conflict" | "error";
  message?: string;
  createdAt: string;
};

async function db() {
  return openDB(DB_NAME, 1, {
    upgrade(database) {
      if (!database.objectStoreNames.contains("queue")) {
        database.createObjectStore("queue", { keyPath: "id" });
      }
    },
  });
}

export async function enqueueStatus(item: QueueItem) {
  const database = await db();
  await database.put("queue", item);
}

export async function listQueue(): Promise<QueueItem[]> {
  const database = await db();
  return database.getAll("queue");
}

export async function saveQueueItem(item: QueueItem) {
  const database = await db();
  await database.put("queue", item);
}

export async function removeQueueItem(id: string) {
  const database = await db();
  await database.delete("queue", id);
}

export async function clearPrivateData() {
  const database = await db();
  await database.clear("queue");
  if ("caches" in window) {
    const keys = await caches.keys();
    await Promise.all(keys.map((key) => caches.delete(key)));
  }
}
