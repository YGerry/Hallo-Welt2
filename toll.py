#!/usr/bin/env python3

import paramiko
import os
import getpass
import shlex
from datetime import datetime
from pathlib import Path

# --------------------------------------------------
# KONFIGURATION
# --------------------------------------------------

SERVER = "80.70.184.31"
SSH_PORT = 22
SSH_USER = "ubuntu"

# Webverzeichnis auf dem Server
WEB_ROOT = "/var/www/html"

# MySQL / MariaDB
DB_NAME = "joomla"
DB_USER = "joomla_user"

# Zielverzeichnis auf dem PC
BACKUP_DIR = Path.home() / "Backups" / "Webserver"

# --------------------------------------------------

def main():

    BACKUP_DIR.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")

    remote_tar = f"/tmp/webbackup_{timestamp}.tar.gz"
    remote_sql = f"/tmp/dbbackup_{timestamp}.sql"
    remote_cnf = f"/tmp/dbbackup_{timestamp}.cnf"

    local_tar = BACKUP_DIR / f"webbackup_{timestamp}.tar.gz"
    local_sql = BACKUP_DIR / f"dbbackup_{timestamp}.sql"

    db_password = getpass.getpass("Datenbankpasswort: ")

    ssh = paramiko.SSHClient()

    # Bekannte SSH-Hostschlüssel verwenden
    ssh.load_system_host_keys()
    ssh.set_missing_host_key_policy(paramiko.RejectPolicy())

    print("Verbinde mit Webserver ...")

    try:
        ssh_password = getpass.getpass("SSH-Passwort: ")
       ssh.connect(
            hostname=SERVER,
            port=SSH_PORT,
            username=SSH_USER,
            password=ssh_password,
            look_for_keys=False,
            allow_agent=False,
            timeout=20
        )

        sftp = ssh.open_sftp()

        # Temporäre MySQL-Konfiguration erstellen
        cnf_content = (
            "[client]\n"
            f"user={DB_USER}\n"
            f"password={db_password}\n"
        )

        with sftp.file(remote_cnf, "w") as f:
            f.write(cnf_content)

        sftp.chmod(remote_cnf, 0o600)

        print("Erstelle Webverzeichnis-Archiv ...")

        command_tar = (
            f"tar -czf {shlex.quote(remote_tar)} "
            f"-C {shlex.quote(WEB_ROOT)} ."
        )

        stdin, stdout, stderr = ssh.exec_command(command_tar)

        exit_code = stdout.channel.recv_exit_status()

        if exit_code != 0:
            raise RuntimeError(stderr.read().decode())

        print("Erstelle MySQL-Dump ...")

        command_sql = (
            f"mysqldump "
            f"--defaults-extra-file={shlex.quote(remote_cnf)} "
            f"--single-transaction "
            f"--quick "
            f"{shlex.quote(DB_NAME)} "
            f"> {shlex.quote(remote_sql)}"
        )

        stdin, stdout, stderr = ssh.exec_command(command_sql)

        exit_code = stdout.channel.recv_exit_status()

        if exit_code != 0:
            raise RuntimeError(stderr.read().decode())

        print("Lade Dateien auf den PC herunter ...")

        sftp.get(remote_tar, str(local_tar))
        sftp.get(remote_sql, str(local_sql))

        print("\nBackup erfolgreich!")
        print(f"Webarchiv: {local_tar}")
        print(f"Datenbank: {local_sql}")

        # Temporäre Dateien auf dem Server löschen
        cleanup = (
            f"rm -f {shlex.quote(remote_tar)} "
            f"{shlex.quote(remote_sql)} "
            f"{shlex.quote(remote_cnf)}"
        )

        ssh.exec_command(cleanup)

        sftp.close()

    except Exception as e:
        print(f"\nFehler: {e}")

    finally:
        ssh.close()


if __name__ == "__main__":
    main()
