(function () {
    function loadMermaid() {
        return new Promise(function (resolve, reject) {
            if (window.mermaid) {
                resolve(window.mermaid);
                return;
            }
            var script = document.createElement("script");
            script.src = "https://cdn.jsdelivr.net/npm/mermaid@11.12.2/dist/mermaid.min.js";
            script.onload = function () { resolve(window.mermaid); };
            script.onerror = reject;
            document.head.appendChild(script);
        });
    }

    function prepareMermaidBlocks() {
        document.querySelectorAll("pre > code.language-mermaid").forEach(function (code) {
            var container = document.createElement("div");
            container.className = "mermaid";
            container.textContent = code.textContent;
            code.parentElement.replaceWith(container);
        });
    }

    document.addEventListener("DOMContentLoaded", function () {
        prepareMermaidBlocks();
        if (!document.querySelector(".mermaid")) return;
        loadMermaid().then(function (mermaid) {
            mermaid.initialize({
                startOnLoad: false,
                securityLevel: "strict",
                theme: "default",
                flowchart: { htmlLabels: false, curve: "linear" },
                sequence: { useMaxWidth: true, wrap: true }
            });
            mermaid.run({ querySelector: ".mermaid" });
        }).catch(function (error) {
            console.error("Mermaid 加载失败：", error);
        });
    });
})();
