"""python -m scripts.check_connection [--database fatura_...]"""
import argparse
import sys
from app.database import VeritabaniYoneticisi


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--database')
    parser.add_argument('--ping-only', action='store_true')
    args = parser.parse_args()
    try:
        if args.ping_only:
            from pymongo import MongoClient
            from app.database import configuration
            uri, name = configuration(name=args.database)
            with MongoClient(uri, serverSelectionTimeoutMS=4000, connectTimeoutMS=4000) as client:
                client.admin.command('ping')
            print('MongoDB ping başarılı.')
            return 0
        manager = VeritabaniYoneticisi(args.database)
        print(f'MongoDB ping başarılı. Veritabanı: {manager.name}')
        manager.close()
        return 0
    except Exception:
        print('MongoDB bağlantısı başarısız. Servisi ve .env ayarlarını kontrol edin.', file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
