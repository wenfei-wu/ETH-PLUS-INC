# 在网计算规范阅读站

网站以联盟仓库 `inc-v1.2/README.md` 和 `inc-v1.2/docs/` 下的三册 Markdown 为内容源。图件来自 `inc-v1.2/assets/`。发布目录为仓库根目录下的 `docs/`。其中所有页面、图件及检索索引均可离线使用。

## 首次发布

1. 确认发布分支的 `docs/` 和 `pages/` 已通过 PR 合并到联盟仓库的 `main`，保留 `docs/.nojekyll`。
2. 由有权限的维护者进入 [联盟仓库 Pages 设置](https://github.com/ETH-PLUS/ETH-PLUS-INC/settings/pages)，在 Build and deployment 中选择 **Deploy from a branch**，分支选择 **main**，目录选择 **/docs**，保存。
3. 查看 [Actions](https://github.com/ETH-PLUS/ETH-PLUS-INC/actions) 的 Pages 构建和部署结果，以 Settings 中显示的实际地址为准。默认项目地址预计为 `https://eth-plus.github.io/ETH-PLUS-INC/`。
4. 从线上入口打开三册，在搜索框中输入 IncManager，核对第二册第 2.2 节和插图。验证第 1 册到第 3 册的交叉引用，再更新对外二维码。

[GitHub 官方发布源配置说明](https://docs.github.com/en/pages/getting-started-with-github-pages/configuring-a-publishing-source-for-your-github-pages-site)

## 更新规范

先修改 Markdown 或原图。站点直接发布预构建文件，单独更新 Markdown 不会重建网站。使用 Python 3.12 在仓库根目录执行以下命令。

```sh
python -m pip install -r pages/requirements.txt
python pages/build.py
git diff --check
```

构建脚本验证本地目标、跨卷锚点及页面内 ID。直接在浏览器打开 `docs/index.html` 可预览。检查新增及删除的图片，确保 `docs/assets/` 和原图目录同步。将更新后的原文、资源和生成的 `docs/` 一起提交。样式和搜索行为在 `pages/reader.css` 与 `pages/reader.js` 中维护。

如需回退，在分支上还原对应发布变更，检查生成文件与 Markdown 的版本匹配后再合并。
