import asyncio
import asyncpg
import sys

async def test_username(user):
    region = 'ap-southeast-1'
    url = f"postgresql://{user}:Database%408138063728@aws-0-{region}.pooler.supabase.com:6543/postgres"
    print(f"Testing username '{user}'...")
    try:
        conn = await asyncio.wait_for(asyncpg.connect(url, statement_cache_size=0), timeout=10)
        print(f"   SUCCESS with {user}!")
        await conn.close()
        return True
    except Exception as e:
        print(f"   Failed with {user}: {str(e)[:100]}")
        return False

async def main():
    users = [
        'postgres.spzsyvxmtsmtoxngmxzr',
        'spzsyvxmtsmtoxngmxzr',
        'postgres',
        'spzsyvxmtsmtoxngmxzr.postgres'
    ]
    for u in users:
        if await test_username(u):
            break

if __name__ == '__main__':
    asyncio.run(main())
