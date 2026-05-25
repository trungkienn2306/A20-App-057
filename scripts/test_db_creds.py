import asyncio
import asyncpg

async def test_conn(user, password, db):
    url = f"postgresql://{user}:{password}@localhost:5432/{db}"
    print(f"Testing {url}...")
    try:
        conn = await asyncpg.connect(url)
        print(f"  SUCCESS!")
        await conn.close()
        return True
    except Exception as e:
        print(f"  FAILED: {e}")
        return False

async def main():
    creds = [
        ("admin", "admin_password", "ai20k_db"),
        ("postgres", "postgres", "postgres"),
        ("postgres", "admin_password", "postgres"),
        ("admin", "admin", "ai20k_db"),
    ]
    for u, p, d in creds:
        if await test_conn(u, p, d):
            print(f"\nFOUND WORKING CREDENTIALS: {u}:{p}@{d}")
            break

if __name__ == "__main__":
    asyncio.run(main())
