# 本地启动说明

这是可以上传到 GitHub 的独立发布版。使用者的数据保存在自己的电脑，不需要连接作者的电脑或实验室服务器。

## 给使用者

1. 在 [GitHub 仓库](https://github.com/QuarYwuu/omics-workbench) 点击 **Code → Download ZIP**，解压到可写的文件夹；也可以运行 `git clone https://github.com/QuarYwuu/omics-workbench.git`。
2. Windows 双击 **start.bat**；Linux 运行 **bash start.sh**。macOS 先用 Homebrew 安装 `libomp`，再运行脚本。
3. 首次启动需要联网，会自动安装 uv、Python 3.11 和独立依赖环境，可能需要几分钟。
4. 浏览器打开后选择文件，上传自己的 CSV/XLSX；或者点击 **Load example dataset** 熟悉流程。
5. 保持启动窗口打开。结束时按 Ctrl+C，再关闭窗口。

Python 和依赖不会安装到原有项目环境里。后续启动会复用 `.venv`。界面是英文，文件格式见 [DATA_FORMAT.md](docs/DATA_FORMAT.md)。

项目和结果在 `workspace/`。更换版本前先停止任务并备份这个目录。程序不包含个人账号隔离，不应直接改成公网访问。

## 给仓库拥有者

这个发布包不包含你的真实矩阵、注释、历史遗传算法记录、截图或分析结果。示例是独立生成的模拟数据。通路富集通过用户上传的 `pathway,compound_id` 文件运行，不随仓库附带外部数据库全量缓存。

在 GitHub 创建一个空仓库，然后在本目录运行以下命令，将占位地址换成自己的仓库地址：

```sh
git init -b main
git add .
git commit -m "Initial Omics Workbench release"
git remote add origin https://github.com/YOUR_USERNAME/omics-workbench.git
git push -u origin main
```

首次提交前检查 `git status`，确认没有加入个人数据。`.gitignore` 默认排除 `workspace/` 和 `.venv/`。不要使用 `git add -f` 强制加入这些目录。

对方只需要下载 ZIP 或克隆，再运行启动脚本。GitHub Pages 不能运行这个 Python 后端。项目尚未指定开源许可证。

如果安装失败，保留启动窗口中的错误文本。不要反复安装全局 Python 包；先检查联网和下载源是否可达。首次安装并非离线安装。
