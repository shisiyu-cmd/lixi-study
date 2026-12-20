using System;
using System.Collections.Generic;
using System.Drawing;
using System.Windows.Forms;

/// <summary>
/// Native WinForms MenuStrip dispatching commands to the React workbench through a single command bus.
/// Displays shortcut hints without hijacking text-input or IME shortcuts inside WebView2.
/// </summary>
internal sealed class DesktopCommands
{
    public readonly MenuStrip Strip;
    private readonly Action<string> dispatch;
    private readonly Action requestExit;
    private readonly Action requestRestart;
    private readonly Dictionary<string, ToolStripMenuItem> items = new Dictionary<string, ToolStripMenuItem>();

    public DesktopCommands(Action<string> dispatch, Action requestExit, Action requestRestart)
    {
        this.dispatch = dispatch;
        this.requestExit = requestExit;
        this.requestRestart = requestRestart;

        Strip = new MenuStrip
        {
            Dock = DockStyle.Top,
            BackColor = Color.FromArgb(248, 250, 252),
            ForeColor = Color.FromArgb(30, 41, 59),
            Font = new Font("Microsoft YaHei UI", 9F),
            Padding = new Padding(6, 2, 6, 2),
            RenderMode = ToolStripRenderMode.System
        };

        var fileMenu = new ToolStripMenuItem("文件(&F)");
        fileMenu.DropDownItems.Add(MakeItem("paper.new", "新建试卷", "Ctrl+N"));
        fileMenu.DropDownItems.Add(MakeItem("workspace.recent", "打开最近文档…", "Ctrl+O"));
        fileMenu.DropDownItems.Add(MakeItem("doc.save", "保存当前工作", "Ctrl+S"));
        fileMenu.DropDownItems.Add(MakeItem("doc.print", "印前检查与导出…", "Ctrl+P"));
        fileMenu.DropDownItems.Add(new ToolStripSeparator());
        fileMenu.DropDownItems.Add(MakeItem("system.maintenance", "数据备份与维护"));
        fileMenu.DropDownItems.Add(new ToolStripSeparator());
        var exitItem = new ToolStripMenuItem("退出理析学情") { ShortcutKeyDisplayString = "Alt+F4" };
        exitItem.Click += delegate { this.requestExit(); };
        fileMenu.DropDownItems.Add(exitItem);

        var editMenu = new ToolStripMenuItem("编辑(&E)");
        editMenu.DropDownItems.Add(MakeItem("edit.undo", "撤销", "Ctrl+Z"));
        editMenu.DropDownItems.Add(MakeItem("edit.redo", "重做", "Ctrl+Y"));
        editMenu.DropDownItems.Add(new ToolStripSeparator());
        editMenu.DropDownItems.Add(MakeItem("command.palette", "查找命令…", "Ctrl+K"));

        var viewMenu = new ToolStripMenuItem("视图(&V)");
        viewMenu.DropDownItems.Add(MakeItem("nav.dashboard", "学情总览"));
        viewMenu.DropDownItems.Add(MakeItem("nav.papers", "智能出卷"));
        viewMenu.DropDownItems.Add(MakeItem("nav.builder", "试卷工坊"));
        viewMenu.DropDownItems.Add(MakeItem("nav.exams", "拍卷与复核"));
        viewMenu.DropDownItems.Add(MakeItem("nav.kg", "教材知识库"));
        viewMenu.DropDownItems.Add(new ToolStripSeparator());
        viewMenu.DropDownItems.Add(MakeItem("tab.next", "下一个工作标签", "Ctrl+Tab"));
        viewMenu.DropDownItems.Add(MakeItem("tab.close", "关闭当前标签", "Ctrl+W"));

        var teachMenu = new ToolStripMenuItem("教学(&T)");
        teachMenu.DropDownItems.Add(MakeItem("present.inline", "讲解模式（学生题面）"));
        teachMenu.DropDownItems.Add(MakeItem("present.window", "投屏到副屏 / 独立学生窗"));
        teachMenu.DropDownItems.Add(MakeItem("present.close", "结束投屏并清屏"));
        teachMenu.DropDownItems.Add(new ToolStripSeparator());
        teachMenu.DropDownItems.Add(MakeItem("grading.batch", "批量导入阅卷"));
        teachMenu.DropDownItems.Add(MakeItem("tasks.open", "后台任务中心"));

        var toolsMenu = new ToolStripMenuItem("工具(&O)");
        toolsMenu.DropDownItems.Add(MakeItem("nav.ai", "模型供应商与系统设置"));
        toolsMenu.DropDownItems.Add(MakeItem("exports.history", "本次导出记录"));
        toolsMenu.DropDownItems.Add(MakeItem("system.diagnostics", "系统诊断与健康状态"));
        toolsMenu.DropDownItems.Add(new ToolStripSeparator());
        var restartItem = new ToolStripMenuItem("重新启动本机服务");
        restartItem.Click += delegate { this.requestRestart(); };
        toolsMenu.DropDownItems.Add(restartItem);

        var helpMenu = new ToolStripMenuItem("帮助(&H)");
        helpMenu.DropDownItems.Add(MakeItem("help.shortcuts", "键盘快捷键说明"));
        helpMenu.DropDownItems.Add(MakeItem("help.about", "关于理析学情"));

        Strip.Items.AddRange(new ToolStripItem[] {
            fileMenu, editMenu, viewMenu, teachMenu, toolsMenu, helpMenu
        });

        UpdateCapabilities(false, false, false, false, false, false, false, false);
    }

    private ToolStripMenuItem MakeItem(string id, string text, string shortcutHint = null)
    {
        var item = new ToolStripMenuItem(text);
        if (!String.IsNullOrEmpty(shortcutHint)) item.ShortcutKeyDisplayString = shortcutHint;
        item.Click += delegate { dispatch(id); };
        items[id] = item;
        return item;
    }

    private void SetItem(string id, bool enabled, string disabledReason)
    {
        ToolStripMenuItem item;
        if (!items.TryGetValue(id, out item)) return;
        item.Enabled = enabled;
        item.ToolTipText = enabled ? String.Empty : disabledReason;
    }

    public void UpdateCapabilities(
        bool authenticated,
        bool isTeacher,
        bool canSave,
        bool canPrint,
        bool canUndo,
        bool canRedo,
        bool canPresent,
        bool presentationOpen)
    {
        string needLogin = "请先登录账号";
        string needTeacher = "仅教师工作台可用";

        SetItem("paper.new", authenticated && isTeacher, authenticated ? needTeacher : needLogin);
        SetItem("workspace.recent", authenticated && isTeacher, authenticated ? needTeacher : needLogin);
        SetItem("doc.save", authenticated && canSave, authenticated ? "当前文档无待保存修改或不支持手动保存" : needLogin);
        SetItem("doc.print", authenticated && canPrint, authenticated ? "请先打开一份有打印权限的试卷" : needLogin);
        SetItem("system.maintenance", authenticated && isTeacher, authenticated ? needTeacher : needLogin);

        SetItem("edit.undo", authenticated && canUndo, authenticated ? "当前没有可撤销的操作" : needLogin);
        SetItem("edit.redo", authenticated && canRedo, authenticated ? "当前没有可重做的操作" : needLogin);
        SetItem("command.palette", authenticated, needLogin);

        SetItem("nav.dashboard", authenticated && isTeacher, authenticated ? needTeacher : needLogin);
        SetItem("nav.papers", authenticated && isTeacher, authenticated ? needTeacher : needLogin);
        SetItem("nav.builder", authenticated && isTeacher, authenticated ? needTeacher : needLogin);
        SetItem("nav.exams", authenticated && isTeacher, authenticated ? needTeacher : needLogin);
        SetItem("nav.kg", authenticated && isTeacher, authenticated ? needTeacher : needLogin);
        SetItem("tab.next", authenticated && isTeacher, authenticated ? needTeacher : needLogin);
        SetItem("tab.close", authenticated && isTeacher, authenticated ? needTeacher : needLogin);

        SetItem("present.inline", authenticated && canPresent, authenticated ? "请先打开一份试卷" : needLogin);
        SetItem("present.window", authenticated && canPresent, authenticated ? "请先打开一份试卷" : needLogin);
        SetItem("present.close", presentationOpen, "当前未开启独立投屏窗口");
        SetItem("grading.batch", authenticated && isTeacher, authenticated ? needTeacher : needLogin);
        SetItem("tasks.open", authenticated && isTeacher, authenticated ? needTeacher : needLogin);

        SetItem("nav.ai", authenticated && isTeacher, authenticated ? needTeacher : needLogin);
        SetItem("exports.history", authenticated, needLogin);
        SetItem("system.diagnostics", authenticated && isTeacher, authenticated ? needTeacher : needLogin);
        SetItem("help.shortcuts", true, String.Empty);
        SetItem("help.about", true, String.Empty);
    }
}
