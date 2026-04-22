#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
数据备份助手 - Data Backup Assistant
支持：文件备份、数据库备份、增量备份、恢复
"""

import os
import sys
import argparse
import sqlite3
import shutil
import hashlib
import json
from datetime import datetime
from pathlib import Path


class BackupAssistant:
    def __init__(self, db_path: str = "backup.db"):
        self.db_path = db_path
        self.init_db()
    
    def init_db(self):
        """初始化数据库"""
        conn = sqlite3.connect(self.db_path)
        c = conn.cursor()
        
        c.execute('''CREATE TABLE IF NOT EXISTS backups (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            source TEXT NOT NULL,
            destination TEXT NOT NULL,
            timestamp TEXT NOT NULL,
            size INTEGER,
            file_count INTEGER,
            type TEXT,
            status TEXT DEFAULT 'success'
        )''')
        
        c.execute('''CREATE TABLE IF NOT EXISTS files (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            backup_id INTEGER,
            path TEXT NOT NULL,
            hash TEXT,
            size INTEGER,
            modified TEXT,
            FOREIGN KEY (backup_id) REFERENCES backups(id)
        )''')
        
        conn.commit()
        conn.close()
    
    def calculate_hash(self, file_path: str) -> str:
        """计算文件MD5哈希"""
        hasher = hashlib.md5()
        with open(file_path, 'rb') as f:
            for chunk in iter(lambda: f.read(4096), b''):
                hasher.update(chunk)
        return hasher.hexdigest()
    
    def backup_files(self, source: str, destination: str, name: str = None, incremental: bool = False):
        """备份文件"""
        if not os.path.exists(source):
            print(f"错误: 源路径不存在 - {source}")
            return False
        
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        backup_name = name or f"backup_{timestamp}"
        backup_dir = os.path.join(destination, backup_name)
        
        if not os.path.exists(destination):
            os.makedirs(destination)
        
        if os.path.exists(backup_dir):
            print(f"错误: 备份目录已存在 - {backup_dir}")
            return False
        
        os.makedirs(backup_dir)
        
        # 记录备份信息
        conn = sqlite3.connect(self.db_path)
        c = conn.cursor()
        
        c.execute('''INSERT INTO backups (name, source, destination, timestamp, type, status)
                     VALUES (?, ?, ?, ?, ?, ?)''',
                  (backup_name, source, backup_dir, timestamp, 'files', 'running'))
        
        backup_id = c.lastrowid
        conn.commit()
        
        total_size = 0
        file_count = 0
        
        try:
            # 复制文件
            if os.path.isfile(source):
                shutil.copy2(source, backup_dir)
                file_hash = self.calculate_hash(os.path.join(backup_dir, os.path.basename(source)))
                file_size = os.path.getsize(source)
                total_size += file_size
                file_count = 1
                
                c.execute('''INSERT INTO files (backup_id, path, hash, size, modified)
                             VALUES (?, ?, ?, ?, ?)''',
                          (backup_id, os.path.basename(source), file_hash, file_size, 
                           datetime.fromtimestamp(os.path.getmtime(source)).isoformat()))
            
            else:
                # 目录备份
                last_backup = None
                if incremental:
                    c.execute('''SELECT destination, timestamp FROM backups 
                                 WHERE source = ? AND status = 'success' AND type = 'files'
                                 ORDER BY timestamp DESC LIMIT 1''', (source,))
                    row = c.fetchone()
                    if row:
                        last_backup = row[0]
                        print(f"增量备份，上次备份: {row[1]}")
                
                for root, dirs, files in os.walk(source):
                    rel_path = os.path.relpath(root, source)
                    dest_dir = os.path.join(backup_dir, rel_path)
                    
                    if not os.path.exists(dest_dir):
                        os.makedirs(dest_dir)
                    
                    for file in files:
                        src_file = os.path.join(root, file)
                        dest_file = os.path.join(dest_dir, file)
                        
                        # 增量备份检查
                        if last_backup and incremental:
                            old_file = os.path.join(last_backup, rel_path, file)
                            if os.path.exists(old_file):
                                old_hash = self.calculate_hash(old_file)
                                new_hash = self.calculate_hash(src_file)
                                if old_hash == new_hash:
                                    continue  # 文件未改变，跳过
                        
                        shutil.copy2(src_file, dest_file)
                        file_hash = self.calculate_hash(dest_file)
                        file_size = os.path.getsize(dest_file)
                        total_size += file_size
                        file_count += 1
                        
                        c.execute('''INSERT INTO files (backup_id, path, hash, size, modified)
                                     VALUES (?, ?, ?, ?, ?)''',
                                  (backup_id, os.path.join(rel_path, file), file_hash, file_size,
                                   datetime.fromtimestamp(os.path.getmtime(src_file)).isoformat()))
            
            # 更新备份状态
            c.execute('''UPDATE backups SET size = ?, file_count = ?, status = 'success'
                         WHERE id = ?''', (total_size, file_count, backup_id))
            conn.commit()
            
            print(f"✓ 备份完成: {backup_name}")
            print(f"  文件数: {file_count}")
            print(f"  总大小: {total_size / 1024 / 1024:.2f} MB")
            print(f"  目标: {backup_dir}")
            
            return True
            
        except Exception as e:
            c.execute('''UPDATE backups SET status = 'failed' WHERE id = ?''', (backup_id,))
            conn.commit()
            print(f"✗ 备份失败: {e}")
            return False
        
        finally:
            conn.close()
    
    def restore_backup(self, backup_name: str, restore_to: str = None):
        """恢复备份"""
        conn = sqlite3.connect(self.db_path)
        c = conn.cursor()
        
        c.execute('''SELECT source, destination, timestamp FROM backups 
                     WHERE name = ? AND status = 'success' ORDER BY timestamp DESC LIMIT 1''',
                  (backup_name,))
        
        row = c.fetchone()
        if not row:
            print(f"错误: 未找到备份 - {backup_name}")
            conn.close()
            return False
        
        source, backup_dir, timestamp = row
        restore_dir = restore_to or source
        
        print(f"恢复备份: {backup_name} ({timestamp})")
        print(f"源: {backup_dir}")
        print(f"目标: {restore_dir}")
        
        try:
            if os.path.exists(restore_dir):
                # 创建备份目录的备份
                temp_backup = restore_dir + "_pre_restore"
                if os.path.exists(temp_backup):
                    shutil.rmtree(temp_backup)
                shutil.move(restore_dir, temp_backup)
                print(f"已备份当前文件到: {temp_backup}")
            
            shutil.copytree(backup_dir, restore_dir)
            
            c.execute('''SELECT COUNT(*) FROM files WHERE backup_id = 
                         (SELECT id FROM backups WHERE name = ?)''', (backup_name,))
            file_count = c.fetchone()[0]
            
            print(f"✓ 恢复完成: {file_count} 个文件")
            return True
            
        except Exception as e:
            print(f"✗ 恢复失败: {e}")
            return False
        
        finally:
            conn.close()
    
    def list_backups(self):
        """列出所有备份"""
        conn = sqlite3.connect(self.db_path)
        c = conn.cursor()
        
        c.execute('''SELECT name, source, timestamp, size, file_count, type, status 
                     FROM backups ORDER BY timestamp DESC''')
        
        backups = c.fetchall()
        conn.close()
        
        if not backups:
            print("无备份记录")
            return
        
        print("备份列表:")
        print("-" * 80)
        for b in backups:
            name, source, timestamp, size, count, type_, status = b
            size_mb = size / 1024 / 1024 if size else 0
            print(f"{name} [{status}] - {timestamp}")
            print(f"  源: {source} | 文件: {count} | 大小: {size_mb:.2f} MB")
            print("-" * 80)
    
    def delete_backup(self, backup_name: str):
        """删除备份"""
        conn = sqlite3.connect(self.db_path)
        c = conn.cursor()
        
        c.execute('''SELECT id, destination FROM backups WHERE name = ?''', (backup_name,))
        row = c.fetchone()
        
        if not row:
            print(f"错误: 未找到备份 - {backup_name}")
            conn.close()
            return False
        
        backup_id, backup_dir = row
        
        try:
            if os.path.exists(backup_dir):
                shutil.rmtree(backup_dir)
            
            c.execute('DELETE FROM files WHERE backup_id = ?', (backup_id,))
            c.execute('DELETE FROM backups WHERE id = ?', (backup_id,))
            conn.commit()
            
            print(f"✓ 已删除备份: {backup_name}")
            return True
            
        except Exception as e:
            print(f"✗ 删除失败: {e}")
            return False
        
        finally:
            conn.close()
    
    def export_log(self, output_path: str):
        """导出备份日志"""
        conn = sqlite3.connect(self.db_path)
        c = conn.cursor()
        
        c.execute('''SELECT b.id, b.name, b.source, b.destination, b.timestamp, b.size, 
                     b.file_count, b.type, b.status,
                     f.path, f.hash, f.size, f.modified
                     FROM backups b LEFT JOIN files f ON b.id = f.backup_id''')
        
        data = []
        for row in c.fetchall():
            data.append({
                'backup_id': row[0],
                'backup_name': row[1],
                'source': row[2],
                'destination': row[3],
                'timestamp': row[4],
                'total_size': row[5],
                'file_count': row[6],
                'type': row[7],
                'status': row[8],
                'file_path': row[9],
                'file_hash': row[10],
                'file_size': row[11],
                'file_modified': row[12]
            })
        
        conn.close()
        
        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        
        print(f"✓ 日志已导出到: {output_path}")


def main():
    parser = argparse.ArgumentParser(
        description='数据备份助手 - 文件备份与恢复',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog='''
示例:
  python backup.py create -s ./data -d ./backups -n my_backup
  python backup.py create -s ./data -d ./backups --incremental
  python backup.py restore -n my_backup
  python backup.py list
  python backup.py delete -n my_backup
        '''
    )
    
    subparsers = parser.add_subparsers(dest='command', help='命令')
    
    # create 命令
    create = subparsers.add_parser('create', help='创建备份')
    create.add_argument('-s', '--source', required=True, help='源路径')
    create.add_argument('-d', '--destination', required=True, help='备份目标目录')
    create.add_argument('-n', '--name', help='备份名称')
    create.add_argument('--incremental', action='store_true', help='增量备份')
    
    # restore 命令
    restore = subparsers.add_parser('restore', help='恢复备份')
    restore.add_argument('-n', '--name', required=True, help='备份名称')
    restore.add_argument('-t', '--to', help='恢复目标路径')
    
    # list 命令
    list_cmd = subparsers.add_parser('list', help='列出备份')
    
    # delete 命令
    delete = subparsers.add_parser('delete', help='删除备份')
    delete.add_argument('-n', '--name', required=True, help='备份名称')
    
    # export 命令
    export = subparsers.add_parser('export', help='导出日志')
    export.add_argument('-o', '--output', required=True, help='输出文件')
    
    args = parser.parse_args()
    
    if not args.command:
        parser.print_help()
        sys.exit(1)
    
    assistant = BackupAssistant()
    
    if args.command == 'create':
        assistant.backup_files(args.source, args.destination, args.name, args.incremental)
    
    elif args.command == 'restore':
        assistant.restore_backup(args.name, args.to)
    
    elif args.command == 'list':
        assistant.list_backups()
    
    elif args.command == 'delete':
        assistant.delete_backup(args.name)
    
    elif args.command == 'export':
        assistant.export_log(args.output)


if __name__ == '__main__':
    main()