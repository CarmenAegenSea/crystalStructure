# crystal_viewer.py
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import threading
import plotly.graph_objects as go
from pymatgen.io.cif import CifParser
import os
import pull  # 导入同目录下的 pull.py

# ---------- 绘图函数（支持直接从 Structure 对象绘图）----------
def plot_structure(structure, title="Crystal Structure"):
    """ 根据 pymatgen Structure 对象绘制 3D 晶胞 """
    lattice = structure.lattice
    atom_sites = structure.cart_coords
    atom_elements = [site.species_string for site in structure]

    unique_eles = sorted(list(set(atom_elements)))
    color_list = ['#FF6B6B', '#4ECDC4', '#FFE066', '#9F6BF4', '#6BFFB8', '#FF8A65']
    element_color = {ele: color_list[i % len(color_list)] for i, ele in enumerate(unique_eles)}

    fig = go.Figure()

    for ele, pos in zip(atom_elements, atom_sites):
        fig.add_trace(go.Scatter3d(
            x=[pos[0]], y=[pos[1]], z=[pos[2]],
            mode='markers',
            marker=dict(size=7, color=element_color[ele], opacity=0.9),
            name=ele,
            legendgroup=ele,
            showlegend=True
        ))

    vertices = lattice.get_cartesian_coords([
        [0, 0, 0], [1, 0, 0], [1, 1, 0], [0, 1, 0],
        [0, 0, 1], [1, 0, 1], [1, 1, 1], [0, 1, 1]
    ])
    edges = [[0, 1], [1, 2], [2, 3], [3, 0],
             [4, 5], [5, 6], [6, 7], [7, 4],
             [0, 4], [1, 5], [2, 6], [3, 7]]
    for v1, v2 in edges:
        x = [vertices[v1][0], vertices[v2][0]]
        y = [vertices[v1][1], vertices[v2][1]]
        z = [vertices[v1][2], vertices[v2][2]]
        fig.add_trace(go.Scatter3d(
            x=x, y=y, z=z,
            mode='lines',
            line=dict(color='black', width=3),
            showlegend=False
        ))

    fig.update_layout(
        scene=dict(xaxis_title='X (Å)', yaxis_title='Y (Å)', zaxis_title='Z (Å)',
                   aspectmode='data'),
        title=title,
        title_x=0.5,
        width=800, height=800,
        legend=dict(font=dict(size=12))
    )
    fig.show()


def plot_cif_file(cif_path):
    """ 从本地 CIF 文件绘图 """
    parser = CifParser(cif_path)
    structure = parser.get_structures()[0]
    plot_structure(structure, title=os.path.basename(cif_path))


# ---------- 搜索窗口 ----------
class SearchWindow(tk.Toplevel):
    def __init__(self, master):
        super().__init__(master)
        self.title("在线搜索 Materials Project")
        self.geometry("750x500")
        self.resizable(True, True)

        # 搜索条件输入区
        frame_top = ttk.LabelFrame(self, text="搜索条件", padding=5)
        frame_top.pack(fill="x", padx=10, pady=5)

        ttk.Label(frame_top, text="化学式系统 (如 Fe-O):").grid(row=0, column=0, sticky="w", padx=5, pady=2)
        self.entry_chemsys = ttk.Entry(frame_top, width=25)
        self.entry_chemsys.grid(row=0, column=1, padx=5, pady=2)

        ttk.Label(frame_top, text="元素列表 (逗号分隔，如 Fe,O):").grid(row=1, column=0, sticky="w", padx=5, pady=2)
        self.entry_elements = ttk.Entry(frame_top, width=25)
        self.entry_elements.grid(row=1, column=1, padx=5, pady=2)

        ttk.Label(frame_top, text="元素数量范围 (如 2-3):").grid(row=2, column=0, sticky="w", padx=5, pady=2)
        self.entry_num_elements = ttk.Entry(frame_top, width=25)
        self.entry_num_elements.grid(row=2, column=1, padx=5, pady=2)

        self.var_stable = tk.BooleanVar(value=True)
        ttk.Checkbutton(frame_top, text="仅稳定相", variable=self.var_stable).grid(row=3, column=0, columnspan=2, sticky="w", padx=5, pady=2)

        btn_frame = ttk.Frame(frame_top)
        btn_frame.grid(row=4, column=0, columnspan=2, pady=5)
        ttk.Button(btn_frame, text="开始搜索", command=self.start_search).pack(side="left", padx=5)
        ttk.Button(btn_frame, text="清除结果", command=self.clear_results).pack(side="left", padx=5)

        # 结果表格（关键：先定义 columns）
        frame_table = ttk.LabelFrame(self, text="搜索结果（点击选择材料）", padding=5)
        frame_table.pack(fill="both", expand=True, padx=10, pady=5)

        columns = ("material_id", "formula", "E_form")
        self.tree = ttk.Treeview(frame_table, columns=columns, show="headings", height=12)
        self.tree.heading("material_id", text="Material ID")
        self.tree.heading("formula", text="化学式")
        self.tree.heading("E_form", text="形成能 (eV/atom)")
        self.tree.column("material_id", width=150)
        self.tree.column("formula", width=120)
        self.tree.column("E_form", width=140)

        scrollbar = ttk.Scrollbar(frame_table, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scrollbar.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        scrollbar.grid(row=0, column=1, sticky="ns")
        frame_table.grid_rowconfigure(0, weight=1)
        frame_table.grid_columnconfigure(0, weight=1)

        self.tree.bind("<Double-1>", self.on_item_double_click)

        # 状态栏
        self.status_var = tk.StringVar(value="就绪")
        status_bar = ttk.Label(self, textvariable=self.status_var, relief="sunken", anchor="w")
        status_bar.pack(side="bottom", fill="x")

        self.search_results = []  # 存储原始结果对象

    def start_search(self):
        """ 在新线程中执行搜索，避免界面卡顿 """
        chemsys = self.entry_chemsys.get().strip()
        elements_str = self.entry_elements.get().strip()
        num_elements_str = self.entry_num_elements.get().strip()

        # 解析输入
        elements = None
        if elements_str:
            elements = [e.strip() for e in elements_str.split(",") if e.strip()]

        num_elements = None
        if num_elements_str:
            try:
                parts = num_elements_str.split("-")
                if len(parts) == 2:
                    num_elements = (int(parts[0]), int(parts[1]))
                else:
                    num_elements = int(num_elements_str)
            except:
                messagebox.showerror("错误", "元素数量格式错误，应为 2 或 2-3")
                return

        is_stable = self.var_stable.get()

        # 参数校验：至少一个条件非空
        if not (chemsys or elements or num_elements):
            messagebox.showwarning("提示", "请至少填写一个搜索条件")
            return

        self.status_var.set("正在搜索，请稍候...")
        self.clear_results()
        self.update()

        # 启动线程
        thread = threading.Thread(target=self._search_thread,
                                  args=(elements, chemsys, num_elements, is_stable),
                                  daemon=True)
        thread.start()

    def _search_thread(self, elements, chemsys, num_elements, is_stable):
        """ 线程实际执行的搜索逻辑 """
        try:
            results = pull.search_materials(
                elements=elements,
                chemsys=chemsys,
                num_elements=num_elements,
                is_stable=is_stable,
                limit=100
            )
        except Exception as e:
            self.after(0, lambda: messagebox.showerror("搜索错误", f"API 调用失败：{e}"))
            self.after(0, lambda: self.status_var.set("搜索失败"))
            return

        self.after(0, lambda: self._display_results(results))

    def _display_results(self, results):
        """ 在主线程中更新表格 """
        self.search_results = results
        self.tree.delete(*self.tree.get_children())
        for item in results:
            e_form = item["formation_energy_per_atom"]
            e_form_str = f"{e_form:.3f}" if e_form is not None else "N/A"
            self.tree.insert("", "end", values=(item["material_id"], item["formula"], e_form_str))
        self.status_var.set(f"搜索完成，共 {len(results)} 条结果。双击条目查看结构。")

    def clear_results(self):
        self.tree.delete(*self.tree.get_children())
        self.search_results.clear()
        self.status_var.set("结果已清空")

    def on_item_double_click(self, event):
        """ 双击表格行显示结构 """
        selection = self.tree.selection()
        if not selection:
            return
        index = self.tree.index(selection[0])
        material_data = self.search_results[index]
        structure = material_data["structure"]
        title = f"{material_data['material_id']} : {material_data['formula']}"
        # 在新线程中绘图（Plotly show 会阻塞，因此用 after 异步）
        self.after(10, lambda: plot_structure(structure, title))


# ---------- 主窗口 ----------
class MainApp:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title("晶体结构查看器")
        self.root.geometry("320x180")
        self.root.resizable(False, False)

        ttk.Label(self.root, text="请选择操作", font=("Microsoft YaHei", 12)).pack(pady=20)

        ttk.Button(self.root, text="打开本地 CIF 文件", command=self.open_local_file,
                   width=20).pack(pady=5)
        ttk.Button(self.root, text="在线搜索 Materials Project", command=self.open_search_window,
                   width=20).pack(pady=5)
        ttk.Button(self.root, text="退出", command=self.root.quit, width=20).pack(pady=5)

    def open_local_file(self):
        filepath = filedialog.askopenfilename(
            title="选择 CIF 文件",
            filetypes=[("CIF files", "*.cif"), ("All files", "*.*")]
        )
        if filepath:
            try:
                plot_cif_file(filepath)
            except Exception as e:
                messagebox.showerror("错误", f"加载 CIF 失败：{e}")

    def open_search_window(self):
        SearchWindow(self.root)

    def run(self):
        self.root.mainloop()


if __name__ == "__main__":
    app = MainApp()
    app.run()