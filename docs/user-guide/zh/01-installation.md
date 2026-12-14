<!-- lang-nav -->
> **语言：** [English](../en/01-installation.md) | 简体中文

# 1. 安装

OpenProof 是一个**零运行时依赖**的 Python 包。它调用的分析器
（`gitleaks`、`ruff`、`pytest` 等）是需要你自己安装的独立程序——
见 [08-external-tools.md](08-external-tools.md)。

## 1.1 先决条件

| 要求 | 说明 |
|---|---|
| Python 3.9 或更高 | `requires-python = ">=3.9"`。本发布候选版只在 CPython 3.13 上实际运行过。 |
| pip | `python -m pip --version` |
| git（可选） | 没有它时，OpenProof 会改为扫描所有源文件，而非 diff。 |
| `setuptools>=77` + `wheel` | 仅当从**源码包**或检出目录安装时需要，从 wheel 安装时不需要。 |

检查你的解释器：

```bash
python --version
python -m pip --version
```

在 Windows 上如果找不到 `python`，试试 `py --version`；如果 macOS/Linux 上的
`python` 是 Python 2，请改用 `python3`。

## 1.2 从 wheel 安装（推荐）

```bash
python -m pip install openproof-0.1.0rc1-py3-none-any.whl
```

wheel 不会拉取任何依赖。若想安装到隔离环境中：

```bash
python -m venv .venv
# Windows
.venv\Scripts\activate
# macOS / Linux
source .venv/bin/activate

python -m pip install openproof-0.1.0rc1-py3-none-any.whl
```

## 1.3 从源码包安装

构建后端需要 `setuptools>=77`，因为许可证是用 PEP 639 元数据声明的
（`license = "Apache-2.0"`）：

```bash
python -m pip install "setuptools>=77" wheel
python -m pip install openproof-0.1.0rc1.tar.gz
```

如果你处于离线环境且构建依赖不可用，请改装 wheel——它是已经构建好的。

## 1.4 从检出目录安装

```bash
git clone <repository-url> openproof
cd openproof

# A) 完全不安装——直接运行启动脚本
python run.py scan .

# B) 常规安装
python -m pip install .

# C) 可编辑安装（含测试工具）
python -m pip install -e ".[dev]"
```

`python run.py` 会把检出目录加入 `sys.path`，因此它总是使用那个目录里的
代码——开发时很方便，但**不能**证明打包产物可以正常工作。要验证打包产物，
请在干净环境中安装 wheel。

## 1.5 验证安装

```bash
openproof --version        # openproof 0.1.0rc1
openproof scan --help
```

两者都应退出 `0`。如果找不到 `openproof`，说明脚本目录不在 `PATH` 上。
找到它并加入 `PATH`，或者使用模块形式（同一个程序）：

```bash
python -m openproof.cli --version
python -c "import sysconfig; print(sysconfig.get_path('scripts'))"
```

## 1.6 升级与卸载

```bash
python -m pip install --upgrade openproof-<newer>-py3-none-any.whl
python -m pip uninstall openproof
```

升级只替换包本身；已经写出的报告不会被改动。

## 1.7 可选分析器

没有其他必需项，但缺少它们时覆盖率会很低。一个最小可用组合：

```bash
python -m pip install pytest ruff bandit pip-audit
```

`gitleaks` 和 `osv-scanner` 是独立二进制文件——安装命令与验证方法见
[08-external-tools.md](08-external-tools.md)。

## 1.8 常见安装问题

| 现象 | 原因 | 解决 |
|---|---|---|
| `error: invalid command 'bdist_wheel'` | 源码构建时缺少 `wheel` | `python -m pip install "setuptools>=77" wheel` |
| 构建时出现 `License-Expression` / PEP 639 错误 | setuptools 版本过旧 | `python -m pip install --upgrade "setuptools>=77"` |
| `openproof: command not found` | 脚本目录不在 `PATH` 上 | 使用 `python -m openproof.cli`，或把脚本目录加入 `PATH` |
| `No module named openproof` | 装到了另一个解释器里 | 用 `python -m pip` 安装，而不是裸 `pip` |
| 安装时权限被拒绝 | 系统 Python | 使用虚拟环境 |

下一步：[第一次扫描](02-first-scan.md)。
