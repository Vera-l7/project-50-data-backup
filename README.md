# 数据备份助手 | Data Backup Assistant

一个轻量级文件备份与恢复工具，支持增量备份。

## 功能特点

- ✅ 文件/目录完整备份
- ✅ 增量备份（仅备份变更文件）
- ✅ 备份恢复
- ✅ 备份管理（列出/删除）
- ✅ 哈希校验
- ✅ SQLite记录备份历史

## 安装

无需额外依赖，使用Python标准库。

## 使用方法

### 创建备份

```bash
# 完整备份
python backup.py create -s ./data -d ./backups -n my_backup

# 增量备份
python backup.py create -s ./data -d ./backups --incremental
```

### 恢复备份

```bash
# 恢复到原位置
python backup.py restore -n my_backup

# 恢复到指定位置
python backup.py restore -n my_backup -t ./restore_dir
```

### 管理备份

```bash
# 列出所有备份
python backup.py list

# 删除备份
python backup.py delete -n my_backup

# 导出日志
python backup.py export -o backup_log.json
```

## 数据库

备份记录存储在 `backup.db` SQLite数据库中。

## 许可证

MIT License