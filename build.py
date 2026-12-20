import csv, sqlite3, zipfile, io, urllib.request, shutil, sys, tempfile
from decimal import Decimal
from pathlib import Path

root = Path(__file__).resolve().parent


def build():
    with tempfile.TemporaryDirectory(dir=root) as folder:
        tmp = Path(folder) / "new.db"
        archive = root / "olist.zip"
        if not archive.exists():
            archive = Path(folder) / "olist.zip"
            print("Downloading Olist data from Kaggle...")
            with (
                urllib.request.urlopen(
                    "https://www.kaggle.com/api/v1/datasets/download/olistbr/brazilian-ecommerce",
                    timeout=120,
                ) as response,
                archive.open("wb") as out,
            ):
                shutil.copyfileobj(response, out)
        with zipfile.ZipFile(archive) as z:

            def rows(s):
                path = next(n for n in z.namelist() if s in n and n.endswith(".csv"))
                with z.open(path) as stream:
                    yield from csv.DictReader(
                        io.TextIOWrapper(stream, encoding="utf-8-sig", newline="")
                    )

            def cents(v):
                return int(Decimal(v) * 100)

            db = sqlite3.connect(tmp)
            db.executescript("""drop table if exists orders;drop table if exists items;drop table if exists payments;drop table if exists facts;
   create table orders(id integer primary key,m text,state text,buyer integer,status text,late integer);
   create table items(id integer,category text,price integer,freight integer);
   create table payments(id integer,paid integer);
   """)
            customers = {}
            buyers = {}
            for x in rows("customers"):
                customers[x["customer_id"]] = (
                    x["customer_state"],
                    buyers.setdefault(x["customer_unique_id"], len(buyers)),
                )
            trans = {
                x["product_category_name"]: x["product_category_name_english"]
                for x in rows("translation")
            }
            products = {
                x["product_id"]: trans.get(
                    x["product_category_name"], x["product_category_name"] or "unknown"
                )
                for x in rows("products")
            }
            ids = {}
            for i, x in enumerate(rows("orders_dataset")):
                ids[x["order_id"]] = i
                db.execute(
                    "insert into orders values(?,?,?,?,?,?)",
                    (
                        i,
                        x["order_purchase_timestamp"][:7],
                        *customers[x["customer_id"]],
                        x["order_status"],
                        int(
                            x["order_delivered_customer_date"][:10]
                            > x["order_estimated_delivery_date"][:10]
                        )
                        if x["order_delivered_customer_date"]
                        else None,
                    ),
                )
            db.executemany(
                "insert into items values(?,?,?,?)",
                (
                    (
                        ids[x["order_id"]],
                        products[x["product_id"]],
                        cents(x["price"]),
                        cents(x["freight_value"]),
                    )
                    for x in rows("order_items")
                ),
            )
            db.executemany(
                "insert into payments values(?,?)",
                (
                    (ids[x["order_id"]], cents(x["payment_value"]))
                    for x in rows("order_payments")
                ),
            )
            db.executescript("""create index ii on items(id);create index ip on payments(id);
   create table facts as select o.*,i.sales,i.fee,i.units,p.paid from orders o left join (select id,sum(price) sales,sum(freight) fee,count(*) units from items group by id)i using(id) left join (select id,sum(paid) paid from payments group by id)p using(id);
   create unique index iu on facts(id); create index im on facts(m,status);""")

            db.execute(
                "create table cohort(month text,late integer,before integer,rep30_sum integer,rep30_count integer,rep60_sum integer,rep60_count integer,rep90_sum integer,rep90_count integer,bad_sum integer,bad_count integer)"
            )
            with open(root / "cohorts.csv", encoding="utf8") as f:
                data = csv.reader(f)
                next(data)
                db.executemany(
                    "insert into cohort values (?,?,?,?,?,?,?,?,?,?,?)", data
                )
            if db.execute("select count(*) from facts").fetchone()[0] != 99441:
                raise ValueError("Unexpected order count")
            db.commit()
            db.close()
            tmp.replace(root / "shop.db")


if __name__ == "__main__":
    build()
