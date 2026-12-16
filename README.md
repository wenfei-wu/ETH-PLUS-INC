# 高通量以太网在网计算规范：GitHub mdBook 发布仓库

本目录可以直接作为一个独立 GitHub 仓库发布。它将三份在网计算规范构建为可搜索、可导航、适合公众阅读的 mdBook，并通过 GitHub Actions 自动部署到 GitHub Pages。

## 目录结构

```text
发布/
├── .github/workflows/deploy-pages.yml  # 自动构建和部署
├── book.toml                           # mdBook 配置
├── src/
│   ├── SUMMARY.md                      # 阅读目录
│   ├── README.md                       # 网站首页
│   ├── 01-overview-data-plane.md       # 第 1 册发布副本
│   ├── 02-cluster-control-plane.md      # 第 2 册发布副本
│   └── 03-switch-control-plane.md       # 第 3 册发布副本
├── theme/                              # 中文样式与 Mermaid 渲染
└── scripts/
    ├── build.ps1                       # 本地构建/预览
    └── validate.ps1                    # 发布前 Markdown 检查
```

`src` 中三份规范由联盟 2026 年 11 月 18 日 Word 稿转换而来，本仓库发布时以这些 Markdown 文件为准。

## 一、本地准备

### 1. 安装 Git

确认命令可用：

```powershell
git --version
```

### 2. 安装 Rust 与 mdBook

先安装 Rust 工具链，再安装与工作流一致的 mdBook 版本：

```powershell
cargo install mdbook --version 0.5.1 --locked
mdbook --version
```

### 3. 本地预览

先运行发布检查：

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\validate.ps1
```

再启动本地预览：

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\build.ps1 -Serve
```

mdBook 默认在本机启动预览服务，并在文件变化后自动重建。仅构建静态网站时运行：

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\build.ps1
```

生成结果位于 `book/`，该目录已被 `.gitignore` 排除，不需要提交。

## 二、创建 GitHub 仓库

目标仓库为 `git@github.com:wenfei-wu/ETH-PLUS-INC.git`。

在 GitHub 网站创建空仓库时：

1. 不要勾选自动创建 README、`.gitignore` 或 License；
2. 若规范暂不适合完全公开，先创建 Private 仓库；
3. 对外公开前，由联盟确认版权、许可协议、版本状态和联系渠道。

然后在本目录执行：

```powershell
git init
git branch -M main
git add .
git commit -m "Publish ETH+ INC specifications with mdBook"
git remote add origin git@github.com:wenfei-wu/ETH-PLUS-INC.git
git push -u origin main
```

## 三、启用 GitHub Pages

首次推送后，在仓库网页中操作：

1. 打开 **Settings → Pages**；
2. 在 **Build and deployment** 下，将 **Source** 选择为 **GitHub Actions**；
3. 打开 **Actions** 页面，等待 `Deploy mdBook to GitHub Pages` 工作流完成；
4. 部署完成后，Pages 页面会显示站点地址。

项目仓库的默认地址通常是：

```text
https://wenfei-wu.github.io/ETH-PLUS-INC/
```

## 四、后续更新流程

每次更新三份 Markdown 规范后：

```powershell
cd <本仓库目录>
git diff --check
git diff
git add src
git commit -m "Update INC specifications"
git push
```

推送到 `main` 后，GitHub Actions 会自动重新构建并更新网站。

## 五、发布前检查清单

- [ ] 三份文档首页的版本号与日期正确；
- [ ] 文档中没有 `【】` 待处理标注；
- [ ] 三册之间的节号、图号和术语引用一致；
- [ ] 未包含内部路径、个人信息、密钥或未公开合作信息；
- [ ] GitHub 仓库的公开范围符合联盟要求；
- [ ] 已确认版权声明和开源/阅读许可；
- [ ] GitHub Actions 构建成功；
- [ ] 桌面和移动浏览器均可阅读，表格可横向滚动；
- [ ] ASCII 字符图在网页中对齐。

## 六、常见问题

### GitHub Actions 报 mdBook 安装失败

重新运行工作流；若 mdBook 版本已下架或 Rust 依赖发生变化，统一修改 `deploy-pages.yml` 和 `scripts/build.ps1` 中的版本号。

### 页面显示 404

确认 Settings → Pages 的 Source 已选择 GitHub Actions，并检查 Actions 中 deploy job 是否成功。仓库改名后，Pages 地址也会变化。

### 中文字符图没有对齐

本站优先使用更纱黑体等中西文等宽字体；读者设备没有该字体时会回退。正式校验仍建议使用已安装 Sarasa Mono SC 的桌面环境。

### 为什么不提交 book 目录

`book/` 是构建产物，由 GitHub Actions 每次重新生成。仓库只保存规范源文件、配置和自动化脚本，避免生成文件污染版本历史。
