"""Real official-SDK stdio session, including initialize/list_tools/call_tool."""
from contextlib import asynccontextmanager
from datetime import timedelta
import os
import sys
from mcp import ClientSession,StdioServerParameters
from mcp.client.stdio import stdio_client


@asynccontextmanager
async def connect(timeout=20,initialization=None,corpus_file=None):
    url=os.getenv("RESEARCHROOTS_MCP_URL")
    if url:
        from mcp.client.streamable_http import streamablehttp_client
        async with streamablehttp_client(url,timeout=timedelta(seconds=timeout),sse_read_timeout=timedelta(seconds=timeout)) as (read,write,_):
            async with ClientSession(read,write,read_timeout_seconds=timedelta(seconds=timeout)) as session:
                initialized=await session.initialize()
                if initialization is not None:initialization.update(initialized.model_dump(by_alias=True,exclude_none=True))
                yield session
        return
    # Do not forward model-provider secrets to a read-only academic server.
    allowed={k:v for k,v in os.environ.items() if k in ("PATH","PYTHONPATH","SYSTEMROOT","TMPDIR","TEMP","TMP","RESEARCHROOTS_ROOT")}
    if corpus_file:allowed["RESEARCHROOTS_CORPUS_FILE"]=str(corpus_file)
    params=StdioServerParameters(command=sys.executable,args=["-B","-m","researchroots.mcp.server"],env=allowed)
    async with stdio_client(params) as (read,write):
        async with ClientSession(read,write,read_timeout_seconds=timedelta(seconds=timeout)) as session:
            initialized=await session.initialize()
            if initialization is not None:initialization.update(initialized.model_dump(by_alias=True,exclude_none=True))
            yield session


async def call(session,name,args):
    result=await session.call_tool(name,args)
    payload=result.structuredContent
    if payload is None:
        import json
        texts=[c.text for c in result.content if getattr(c,"type",None)=="text"]
        try:payload=json.loads("\n".join(texts))
        except ValueError:payload={"error":"\n".join(texts)}
    return {"is_error":result.isError,"data":payload}
