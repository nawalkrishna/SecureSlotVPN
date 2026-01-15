import asyncio
import asyncpg

async def test():
    urls = [
        "postgresql://postgres.spzsyvxmtsmtoxngmxzr:Database%408138063728@aws-0-ap-southeast-1.pooler.supabase.com:6543/postgres",
        "postgresql://postgres.spzsyvxmtsmtoxngmxzr:Database%408138063728@aws-1-ap-southeast-1.pooler.supabase.com:6543/postgres"
    ]
    for url in urls:
        print(f"Testing {url.split('@')[1]}...")
        try:
            conn = await asyncio.wait_for(asyncpg.connect(url, statement_cache_size=0), timeout=10)
            print("   SUCCESS!")
            await conn.close()
            return True
        except Exception as e:
            print(f"   Failed: {e}")
    return False

if __name__ == '__main__':
    asyncio.run(test())
