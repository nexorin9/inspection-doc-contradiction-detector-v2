"""
日志配置模块

提供统一的日志系统配置，支持：
- DEBUG/INFO/WARNING/ERROR 四级日志
- 控制台彩色输出
- 文件日志写入 data/logs/ 目录（按日期滚动）
"""

import logging
import os
import sys
from datetime import datetime
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Optional, Union

# 导入配置管理模块
try:
    from .config import get_logging_config, LoggingConfig
except ImportError:
    # 避免循环导入，提供默认值
    from dataclasses import dataclass

    @dataclass
    class LoggingConfig:
        level: str = "INFO"
        console: bool = True
        file: bool = True
        file_path: str = "data/logs/"
        max_bytes: int = 10485760
        backup_count: int = 5


# ANSI 颜色码
class Colors:
    """终端颜色码"""
    RESET = "\033[0m"
    BLACK = "\033[30m"
    RED = "\033[31m"
    GREEN = "\033[32m"
    YELLOW = "\033[33m"
    BLUE = "\033[34m"
    MAGENTA = "\033[35m"
    CYAN = "\033[36m"
    WHITE = "\033[37m"
    BRIGHT_BLACK = "\033[90m"
    BRIGHT_RED = "\033[91m"
    BRIGHT_GREEN = "\033[92m"
    BRIGHT_YELLOW = "\033[93m"
    BRIGHT_BLUE = "\033[94m"
    BRIGHT_MAGENTA = "\033[95m"
    BRIGHT_CYAN = "\033[96m"
    BRIGHT_WHITE = "\033[97m"


# 日志级别对应的颜色
LOG_LEVEL_COLORS = {
    "DEBUG": Colors.CYAN,
    "INFO": Colors.GREEN,
    "WARNING": Colors.YELLOW,
    "ERROR": Colors.RED,
    "CRITICAL": Colors.BRIGHT_RED + Colors.BRIGHT_YELLOW,
}


class ColoredFormatter(logging.Formatter):
    """
    彩色日志格式化器

    为不同日志级别添加不同的颜色，便于在控制台中快速识别。
    """

    def __init__(self, fmt: Optional[str] = None, datefmt: Optional[str] = None):
        super().__init__(fmt, datefmt)
        # 默认格式
        if fmt is None:
            fmt = "%(asctime)s | %(levelname)-8s | %(message)s"
        if datefmt is None:
            datefmt = "%Y-%m-%d %H:%M:%S"
        self.formatter = logging.Formatter(fmt, datefmt)

    def format(self, record: logging.LogRecord) -> str:
        # 获取级别对应的颜色
        levelname = record.levelname
        color = LOG_LEVEL_COLORS.get(levelname, Colors.RESET)

        # 保存原始级别名称
        original_levelname = record.levelname
        # 添加颜色
        record.levelname = f"{color}{levelname}{Colors.RESET}"

        # 格式化消息
        formatted = self.formatter.format(record)

        # 恢复原始级别名称（避免影响其他地方）
        record.levelname = original_levelname

        return formatted


class DateBasedRotatingFileHandler(RotatingFileHandler):
    """
    基于日期的日志滚动文件处理器

    每天生成一个新的日志文件，按配置保留历史日志。
    """

    def __init__(
        self,
        log_dir: str,
        max_bytes: int = 10485760,
        backup_count: int = 5,
        encoding: str = "utf-8"
    ):
        """
        初始化日志处理器

        Args:
            log_dir: 日志文件目录
            max_bytes: 单个日志文件最大字节数
            backup_count: 保留的备份文件数量
            encoding: 文件编码
        """
        self.log_dir = Path(log_dir)
        self.backup_count = backup_count

        # 确保日志目录存在
        self.log_dir.mkdir(parents=True, exist_ok=True)

        # 生成当天的日志文件名
        today = datetime.now().strftime("%Y-%m-%d")
        log_file = self.log_dir / f"{today}.log"

        # 调用父类初始化
        super().__init__(
            filename=str(log_file),
            maxBytes=max_bytes,
            backupCount=backup_count,
            encoding=encoding
        )

    def rotation_filename(self, default_name: str) -> str:
        """
        生成带日期的日志文件名

        Args:
            default_name: 默认文件名

        Returns:
            带日期的日志文件名
        """
        # 提取基础名称和扩展名
        path = Path(default_name)
        base = path.stem
        ext = path.suffix

        # 生成带日期的名称
        today = datetime.now().strftime("%Y-%m-%d")
        return str(path.parent / f"{base}_{today}{ext}")

    def shouldRollover(self, record: logging.LogRecord) -> bool:
        """
        检查是否需要切换到新的日志文件

        如果当前日期已经变化，需要切换到新的日志文件。
        """
        # 检查当前日期是否与日志文件名中的日期一致
        current_date = datetime.now().strftime("%Y-%m-%d")

        try:
            # 从当前文件名中提取日期
            # 文件名格式: xxx_2024-01-01.log 或 xxx.log (当天)
            basename = Path(self.baseFilename).stem
            parts = basename.rsplit("_", 1)
            if len(parts) == 2:
                file_date = parts[1]
                if file_date != current_date:
                    # 日期已变化，需要切换
                    return True
        except Exception:
            pass

        # 使用自己的基于文件大小的检查（避免父类的 msg 未定义问题）
        if self.stream is None:
            return False
        if self.maxBytes > 0:
            self.stream.seek(0, 2)  # Seek to end of file
            if self.stream.tell() >= self.maxBytes:
                return True
        return False


def setup_logging(
    level: Optional[str] = None,
    console: Optional[bool] = None,
    file_enabled: Optional[bool] = None,
    log_path: Optional[str] = None,
    max_bytes: Optional[int] = None,
    backup_count: Optional[int] = None,
) -> logging.Logger:
    """
    设置日志系统

    Args:
        level: 日志级别 (DEBUG/INFO/WARNING/ERROR)
        console: 是否启用控制台输出
        file_enabled: 是否启用文件输出
        log_path: 日志文件路径
        max_bytes: 单个日志文件最大字节数
        backup_count: 保留的备份文件数量

    Returns:
        配置好的根日志记录器
    """
    # 如果没有提供参数，从配置中获取
    # 检查是否需要从配置加载任何参数
    needs_config = any(v is None for v in [level, console, file_enabled, log_path, max_bytes, backup_count])
    if needs_config:
        try:
            log_config = get_logging_config()
            if level is None:
                level = log_config.level
            if console is None:
                console = log_config.console
            if file_enabled is None:
                file_enabled = log_config.file
            if log_path is None:
                log_path = log_config.file_path
            if max_bytes is None:
                max_bytes = log_config.max_bytes
            if backup_count is None:
                backup_count = log_config.backup_count
        except Exception:
            # 配置获取失败，使用默认值
            if level is None:
                level = "INFO"
            if console is None:
                console = True
            if file_enabled is None:
                file_enabled = True
            if log_path is None:
                log_path = "data/logs/"
            if max_bytes is None:
                max_bytes = 10485760
            if backup_count is None:
                backup_count = 5

    # 转换日志级别字符串为 logging 常量
    numeric_level = getattr(logging, level.upper(), logging.INFO)

    # 获取根日志记录器
    root_logger = logging.getLogger()
    root_logger.setLevel(numeric_level)

    # 清除现有的处理器
    root_logger.handlers.clear()

    # 设置日志格式
    log_format = "%(asctime)s | %(levelname)-8s | %(name)s:%(lineno)d | %(message)s"
    date_format = "%Y-%m-%d %H:%M:%S"

    # 添加控制台处理器
    if console:
        console_handler = logging.StreamHandler(sys.stdout)
        console_handler.setLevel(numeric_level)
        console_formatter = ColoredFormatter(log_format, date_format)
        console_handler.setFormatter(console_formatter)
        root_logger.addHandler(console_handler)

    # 添加文件处理器
    if file_enabled:
        try:
            file_handler = DateBasedRotatingFileHandler(
                log_dir=log_path,
                max_bytes=max_bytes,
                backup_count=backup_count
            )
            file_handler.setLevel(numeric_level)
            file_formatter = logging.Formatter(log_format, date_format)
            file_handler.setFormatter(file_formatter)
            root_logger.addHandler(file_handler)
        except Exception as e:
            # 文件处理器创建失败，记录警告但继续运行
            print(f"Warning: 无法创建日志文件处理器: {e}", file=sys.stderr)

    # 记录初始化信息
    root_logger.info(
        f"日志系统初始化完成 | level={level} | console={console} | file={file_enabled}"
    )

    return root_logger


def get_logger(name: str) -> logging.Logger:
    """
    获取指定名称的日志记录器

    Args:
        name: 日志记录器名称，通常使用 __name__

    Returns:
        日志记录器实例
    """
    return logging.getLogger(name)


def set_log_level(level: str) -> None:
    """
    动态设置日志级别

    Args:
        level: 日志级别 (DEBUG/INFO/WARNING/ERROR)
    """
    numeric_level = getattr(logging, level.upper(), logging.INFO)
    logging.getLogger().setLevel(numeric_level)

    # 同时更新所有处理器的级别
    for handler in logging.getLogger().handlers:
        handler.setLevel(numeric_level)


# 便捷函数：快速记录日志
def debug(message: str, *args, **kwargs) -> None:
    """记录 DEBUG 级别日志"""
    logging.debug(message, *args, **kwargs)


def info(message: str, *args, **kwargs) -> None:
    """记录 INFO 级别日志"""
    logging.info(message, *args, **kwargs)


def warning(message: str, *args, **kwargs) -> None:
    """记录 WARNING 级别日志"""
    logging.warning(message, *args, **kwargs)


def error(message: str, *args, **kwargs) -> None:
    """记录 ERROR 级别日志"""
    logging.error(message, *args, **kwargs)


def critical(message: str, *args, **kwargs) -> None:
    """记录 CRITICAL 级别日志"""
    logging.critical(message, *args, **kwargs)


# 初始化日志系统（延迟初始化，在首次使用时初始化）
_logging_initialized = False


def _ensure_logging_initialized():
    """确保日志系统已初始化"""
    global _logging_initialized
    if not _logging_initialized:
        setup_logging()
        _logging_initialized = True


# 注册初始化钩子
def _init_logging_on_import():
    """在模块导入时自动初始化日志系统（可选）"""
    # 默认不自动初始化，由应用程序显式调用
    pass
