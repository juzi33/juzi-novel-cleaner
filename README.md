# 小说工具箱 Novel Toolbox

一个**完全在本地运行**的 TXT 小说整理工具：清广告乱码、找出完全相同的重复文件、对比同一本书的多个版本并自动留下最新最全的那一版。

不联网、不上传、不需要登录或手机号，没有文件大小和次数限制，免费开源。

![对比小说版本](docs/screenshots/compare-versions.png)

---

## 三个功能

### ① 清理广告 / 乱码

把从各种小说站下载的 TXT 里的牛皮癣清掉，正文一个字不动。

- 删除广告 / 推广行、含网址或邮箱的行、纯符号分隔行
- 清除「本章未完，请点击下一页」「求收藏求月票」这类残句
- 清除乱码字符、行首尾空白与全角空格
- 规范化章节标题（`第12章` `第十二章` `第１２章` 统一）
- 可选：删除全文重复段落、删除所有空行、去汉字之间的空格
- 额外广告关键词可以自己填，逗号或顿号分隔
- **清理前可预览前 3 个文件的清理前后对比**；结果另存到 `原文件夹\清理结果`，**原始文件永不覆盖**

![清理广告](docs/screenshots/clean-ads.png)

### ② 找出重复文件

内容完全一样的文件自动成组，每组保留一个、其余标记为移除。

- 先按文件大小分桶再算哈希，几十万文件也不会把内存吃满
- 勾选「忽略广告 / 空行差异后再比对」，能抓出**同一本书但水印不同**的重复
- 0 字节空文件不会混进结果

![找出重复文件](docs/screenshots/find-duplicates.png)

### ③ 对比小说版本

同一书名的多个版本放在一起比，自动留最新最全的那一版。

- 判断依据：最后一章章号 → 章节数 → 字数 → 文件名的干净程度 → 修改时间
- 每行都写明结论，例如「移除 · 旧版：少 126 章」，不是黑箱
- 点分组行展开看每个版本；**点哪一行就是留哪一版**；可一键「恢复自动建议」
- 只分析「确实有两个以上版本」的书，单本文件不读内容，所以很快
- 按字节报进度并估算剩余时间，随时可取消

---

## 下载与使用

**普通用户**：去 [Releases](../../releases/latest) 下载 `novel-toolbox-v4.0.exe`（点开即下载，不用注册），双击即可。程序会启动一个只对本机开放的小服务，并自动用默认浏览器打开界面（地址形如 `http://127.0.0.1:5xxxx/`）。关掉页面后程序会自动退出。

界面看着像网页，实际所有文件操作都在本机 Python 侧完成，**没有一行网络请求发往外部**。

> 首次运行如果被杀毒软件拦截，是因为单文件打包的 exe 未做代码签名，选择「允许」即可。不放心可以按下面的方式从源码运行。

## 从源码运行

需要 Python 3.9+（Windows 上自带 tkinter，用于弹出系统的选择文件夹对话框）。

```bash
python novel_web.py
```

无浏览器环境下自测：

```bash
set NOVEL_NO_BROWSER=1
set NOVEL_PORT=8765
python novel_web.py
```

## 从源码构建 exe

需要 Node（编译 Tailwind）与 PyInstaller：

```bash
# 1) 编译前端样式
cd web
npm install
npx tailwindcss -i src.css -o styles.css --minify --config tailwind.config.js

# 2) 把前端资源内嵌成 Python 模块
cd ..
python gen_assets.py

# 3) 打包单文件 exe
python -m PyInstaller --noconfirm --onefile --windowed --name "小说清理工具" novel_web.py
```

`build.ps1` 里就是这三步。

---

## 删除是安全的

- 任何删除动作执行前都会弹确认框，写明「几个文件、共多少 MB、移到哪里」
- 默认方式「移到备份文件夹」：在扫描目录的**上一级**生成 `重复文件备份_年月日_时分秒`，随时拖回来
- 也可选「移到回收站」，或明确选择「永久删除」
- 清理功能只写新文件，从不修改原文件

## 命令行

`novel_cleaner.py` 也能脱离界面单独用：

```bash
python novel_cleaner.py --cli 某文件夹          # 清理
python novel_cleaner.py --dupscan 某文件夹      # 查重
python novel_cleaner.py --verscan 某文件夹      # 版本对比
```

## 目录结构

```
novel_cleaner.py    清理 / 查重 / 版本对比的核心逻辑（含 CLI，无界面依赖）
novel_web.py        本地 HTTP 服务 + 接口 + 系统对话框
web/                前端页面源码（Tailwind + 原生 JS，Lucide 图标）
web_assets.py       由 gen_assets.py 生成，把 web/ 内嵌进 Python
gen_assets.py       资源内嵌脚本
build.ps1           一键构建 exe
docs/screenshots/   README 截图（演示数据为虚构书名）
示例/               清理前后的示例文本
使用说明.txt         面向普通用户的中文说明
```

## 隐私

- 不联网、不上传、无账号体系
- 只读你选中目录里的 `.txt` 文件
- 配置（勾选的规则、额外广告词）保存在程序目录的 `配置.json`；扫描缓存保存在 `扫描缓存.json`，可随时删除

## License

[MIT](LICENSE)

## 免责声明

本工具只做文本格式与文件整理，不提供、不分发任何小说内容。请仅对自己拥有合法访问权的文件使用。