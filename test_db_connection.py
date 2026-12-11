import sys
import pyodbc

from config.db_connection import fetch_df, get_connection_string, get_db_connection

EXPECTED_TABLES = [
    "Customers",
    "Products",
    "Technicians",
    "ServiceRequests",
    "RepairJobs",
    "SpareParts",
    "RepairParts",
    "Invoices",
]


def run_connection_check() -> int:
    print("=== ServiceRepairDB Pre-Flight Connection Check ===")
    print("Installed ODBC Drivers:", pyodbc.drivers())

    try:
        conn_str = get_connection_string()
        # Mask password if present before printing diagnostics
        safe_conn_str = ";".join(
            part if not part.upper().startswith("PWD=") else "PWD=********"
            for part in conn_str.split(";")
        )
        print("Connection String (masked):", safe_conn_str)

        with get_db_connection(autocommit=True) as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT @@SERVERNAME, DB_NAME(), @@VERSION")
            server_name, db_name, version_text = cursor.fetchone()
            first_line = str(version_text).splitlines()[0] if version_text else ""
            print(f"[OK] Connected to Server : {server_name}")
            print(f"[OK] Active Database    : {db_name}")
            print(f"[OK] SQL Server Version : {first_line}")

        tables_df = fetch_df(
            """
            SELECT TABLE_NAME
            FROM INFORMATION_SCHEMA.TABLES
            WHERE TABLE_TYPE = 'BASE TABLE'
            """
        )
        existing_tables = set(tables_df["TABLE_NAME"].tolist()) if not tables_df.empty else set()
        missing = [t for t in EXPECTED_TABLES if t not in existing_tables]
        extra = sorted(t for t in existing_tables if t not in EXPECTED_TABLES)

        if missing:
            print(f"[ERROR] Missing required tables: {missing}")
            return 1
        print(f"[OK] All 8 required tables found: {', '.join(EXPECTED_TABLES)}")

        if extra:
            print(f"[WARN] Additional tables detected in database: {extra}")

        print("\n--- Current Table Row Counts ---")
        total_rows = 0
        for tbl in EXPECTED_TABLES:
            count_df = fetch_df(f"SELECT COUNT(*) AS Cnt FROM [dbo].[{tbl}]")
            cnt = int(count_df.iloc[0]["Cnt"]) if not count_df.empty else 0
            total_rows += cnt
            print(f"  {tbl:<16} : {cnt}")
        print(f"  {'TOTAL ROWS':<16} : {total_rows}")

        print("\n[SUCCESS] Database check passed. You can now run: streamlit run app.py")
        return 0

    except pyodbc.Error as db_err:
        print("\n[FAILED] pyodbc / SQL Server error:")
        print(db_err)
        print("\nTroubleshooting tips:")
        print("  1. Check SQL_SERVER (e.g., SHRUTI, localhost, or .\\SQLEXPRESS) and SQL Server service status.")
        print("  2. Verify SQL_DRIVER matches one listed in 'Installed ODBC Drivers' above.")
        print("  3. Confirm ServiceRepairDB exists and your login has access to it.")
        return 1
    except Exception as exc:
        print("\n[FAILED] Configuration or unexpected error:")
        print(exc)
        return 1


if __name__ == "__main__":
    sys.exit(run_connection_check())