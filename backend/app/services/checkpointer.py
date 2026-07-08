from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

_saver: AsyncSqliteSaver | None = None


async def init_checkpointer():
    global _saver
    ctx = AsyncSqliteSaver.from_conn_string("data/memory.db")
    _saver = await ctx.__aenter__()


async def get_checkpointer() -> AsyncSqliteSaver:
    if _saver is None:
        raise RuntimeError("checkpointer not initialized — call init_checkpointer() on startup")
    return _saver


def get_thread_config(session_id: str) -> dict:
    return {
        "configurable": {
            "thread_id": session_id
        }
    }
