# crystal_viewer.py
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import threading
import os
import re
import webbrowser

import plotly.graph_objects as go
from pymatgen.io.cif import CifParser
from pymatgen.analysis.local_env import CrystalNN

import pull
from database_interface import (
    MaterialsProjectDB, MateriaeDB,
    get_materiae_api_key, save_materiae_api_key
)

# ========== 化学式系统解析 ==========
def parse_chemsys(chemsys: str):
    clean = re.sub(r'[\-\s,]+', ',', chemsys.strip())
    elements = [e.strip() for e in clean.split(',') if e.strip()]
    if not elements:
        raise ValueError("化学式系统不能为空")
    num = len(elements)
    return elements, (num, num)


# ========== 可视化核心 ==========
def plot_structure(structure, title="Crystal Structure", show_bonds=True):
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

    if show_bonds:
        try:
            nn = CrystalNN()
            bonded_pairs = set()
            for i, site in enumerate(structure):
                neighbors = nn.get_nn_info(structure, i)
                for neighbor in neighbors:
                    j = neighbor['site_index']
                    pair = tuple(sorted((i, j)))
                    if pair in bonded_pairs:
                        continue
                    bonded_pairs.add(pair)
                    pos1 = structure[i].coords
                    pos2 = structure[j].coords
                    fig.add_trace(go.Scatter3d(
                        x=[pos1[0], pos2[0]],
                        y=[pos1[1], pos2[1]],
                        z=[pos1[2], pos2[2]],
                        mode='lines',
                        line=dict(color='gray', width=1.5),
                        showlegend=False,
                        hoverinfo='none'
                    ))
        except Exception as e:
            print(f"绘制化学键失败: {e}")

    vertices = lattice.get_cartesian_coords([
        [0, 0, 0], [1, 0, 0], [1, 1, 0], [0, 1, 0],
        [0, 0, 1], [1, 0, 1], [1, 1, 1], [0, 1, 1]
    ])
    edges = [
        [0, 1], [1, 2], [2, 3], [3, 0],
        [4, 5], [5, 6], [6, 7], [7, 4],
        [0, 4], [1, 5], [2, 6], [3, 7]
    ]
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
        scene=dict(
            xaxis_title='X (Å)',
            yaxis_title='Y (Å)',
            zaxis_title='Z (Å)',
            aspectmode='data'
        ),
        title=title,
        title_x=0.5,
        width=800,
        height=800,
        legend=dict(font=dict(size=12))
    )
    fig.show()


def plot_cif_file(cif_path):
    parser = CifParser(cif_path)
    structure = parser.get_structures()[0]
    plot_structure(structure, title=os.path.basename(cif_path), show_bonds=True)


#API Key 设置窗口
class SettingsWindow(tk.Toplevel):
    def __init__(self, master):
        super().__init__(master)
        self.title("API 设置")
        self.geometry("500x320")
        self.resizable(False, False)
        self.transient(master)
        self.grab_set()

        frame = ttk.Frame(self, padding=10)
        frame.pack(fill="both", expand=True)

        #Materials Project API Key
        ttk.Label(frame, text="Materials Project API Key:").pack(anchor="w", pady=(0, 5))
        self.mp_key_var = tk.StringVar()
        existing_mp = pull.get_api_key()
        if existing_mp:
            self.mp_key_var.set(existing_mp)
        entry_mp = ttk.Entry(frame, textvariable=self.mp_key_var, width=60, show="*")
        entry_mp.pack(fill="x", pady=(0, 5))

        link_mp = ttk.Label(
            frame,
            text="获取 MP API Key: https://next-gen.materialsproject.org/api",
            foreground="blue",
            cursor="hand2"
        )
        link_mp.pack(anchor="w", pady=(0, 15))
        link_mp.bind("<Button-1>", lambda e: webbrowser.open("https://next-gen.materialsproject.org/api"))

        #Materiae API Key
        ttk.Label(frame, text="Materiae API Key:").pack(anchor="w", pady=(0, 5))
        self.materiae_key_var = tk.StringVar()
        existing_mt = get_materiae_api_key()
        if existing_mt:
            self.materiae_key_var.set(existing_mt)
        entry_mt = ttk.Entry(frame, textvariable=self.materiae_key_var, width=60, show="*")
        entry_mt.pack(fill="x", pady=(0, 5))

        link_mt = ttk.Label(
            frame,
            text="获取 Materiae API Key: https://cmpdc.iphy.ac.cn/materiae/",
            foreground="blue",
            cursor="hand2"
        )
        link_mt.pack(anchor="w", pady=(0, 15))
        link_mt.bind("<Button-1>", lambda e: webbrowser.open("https://cmpdc.iphy.ac.cn/materiae/"))

        btn_frame = ttk.Frame(frame)
        btn_frame.pack(fill="x", pady=(10, 0))
        ttk.Button(btn_frame, text="保存", command=self.save_keys).pack(side="right", padx=5)
        ttk.Button(btn_frame, text="取消", command=self.destroy).pack(side="right", padx=5)

    def save_keys(self):
        mp_key = self.mp_key_var.get().strip()
        materiae_key = self.materiae_key_var.get().strip()

        if mp_key:
            pull.save_api_key(mp_key)
        if materiae_key:
            save_materiae_api_key(materiae_key)

        messagebox.showinfo("成功", "API Key 已保存")
        self.destroy()


#搜索窗口
class SearchWindow(tk.Toplevel):
    def __init__(self, master):
        super().__init__(master)
        self.title("在线搜索")
        self.geometry("800x600")
        self.resizable(True, True)

        #检查是否有任一 API Key
        if not pull.get_api_key() and not get_materiae_api_key():
            messagebox.showwarning("提示", "请先在设置中配置至少一个数据库的 API Key")
            SettingsWindow(master)
            if not pull.get_api_key() and not get_materiae_api_key():
                self.destroy()
                return

        #搜索条件输入区
        frame_top = ttk.LabelFrame(self, text="搜索条件", padding=5)
        frame_top.pack(fill="x", padx=10, pady=5)

        #数据源选择
        ttk.Label(frame_top, text="数据源:").grid(row=0, column=0, sticky="w", padx=5, pady=2)
        self.source_var = tk.StringVar(value="Materials Project")
        source_combo = ttk.Combobox(frame_top, textvariable=self.source_var,
                                    values=["Materials Project", "Materiae"], state="readonly", width=20)
        source_combo.grid(row=0, column=1, padx=5, pady=2)

        ttk.Label(frame_top, text="化学式系统:").grid(row=1, column=0, sticky="w", padx=5, pady=2)
        self.entry_chemsys = ttk.Entry(frame_top, width=30)
        self.entry_chemsys.grid(row=1, column=1, padx=5, pady=2)

        ttk.Label(frame_top, text="元素列表:").grid(row=2, column=0, sticky="w", padx=5, pady=2)
        self.entry_elements = ttk.Entry(frame_top, width=30)
        self.entry_elements.grid(row=2, column=1, padx=5, pady=2)

        ttk.Label(frame_top, text="元素数量范围 (如 2-3):").grid(row=3, column=0, sticky="w", padx=5, pady=2)
        self.entry_num_elements = ttk.Entry(frame_top, width=30)
        self.entry_num_elements.grid(row=3, column=1, padx=5, pady=2)

        self.var_stable = tk.BooleanVar(value=True)
        ttk.Checkbutton(frame_top, text="仅稳定相 (仅 Materials Project 有效)", variable=self.var_stable).grid(
            row=4, column=0, columnspan=2, sticky="w", padx=5, pady=2
        )

        btn_frame = ttk.Frame(frame_top)
        btn_frame.grid(row=5, column=0, columnspan=2, pady=5)
        ttk.Button(btn_frame, text="开始搜索", command=self.start_search).pack(side="left", padx=5)
        ttk.Button(btn_frame, text="清除结果", command=self.clear_results).pack(side="left", padx=5)

        ttk.Label(
            frame_top,
            text="💡 只需填写「化学式系统」，元素列表和数量将自动推导。",
            foreground="gray"
        ).grid(row=6, column=0, columnspan=2, pady=(5, 0))

        # 结果表格
        frame_table = ttk.LabelFrame(self, text="搜索结果（双击条目查看结构）", padding=5)
        frame_table.pack(fill="both", expand=True, padx=10, pady=5)

        columns = ("material_id", "formula", "E_form")
        self.tree = ttk.Treeview(frame_table, columns=columns, show="headings", height=12)
        self.tree.heading("material_id", text="Material ID")
        self.tree.heading("formula", text="化学式")
        self.tree.heading("E_form", text="形成能 (eV/atom)")
        self.tree.column("material_id", width=150)
        self.tree.column("formula", width=150)
        self.tree.column("E_form", width=140)

        scrollbar = ttk.Scrollbar(frame_table, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scrollbar.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        scrollbar.grid(row=0, column=1, sticky="ns")
        frame_table.grid_rowconfigure(0, weight=1)
        frame_table.grid_columnconfigure(0, weight=1)

        self.tree.bind("<Double-1>", self.on_item_double_click)

        self.status_var = tk.StringVar(value="就绪")
        status_bar = ttk.Label(self, textvariable=self.status_var, relief="sunken", anchor="w")
        status_bar.pack(side="bottom", fill="x")

        self.search_results = []

    def _prepare_search_params(self):
        chemsys = self.entry_chemsys.get().strip()
        elements_str = self.entry_elements.get().strip()
        num_elements_str = self.entry_num_elements.get().strip()
        is_stable = self.var_stable.get()

        if chemsys:
            try:
                auto_elements, auto_num = parse_chemsys(chemsys)
                self.entry_elements.delete(0, tk.END)
                self.entry_elements.insert(0, ",".join(auto_elements))
                self.entry_num_elements.delete(0, tk.END)
                self.entry_num_elements.insert(0, f"{auto_num[0]}-{auto_num[1]}" if auto_num[0] != auto_num[1] else str(auto_num[0]))
                return auto_elements, chemsys, auto_num, is_stable
            except ValueError as e:
                messagebox.showerror("解析错误", f"化学式系统无效: {e}")
                return None, None, None, None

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
                return None, None, None, None

        if not (chemsys or elements):
            messagebox.showwarning("提示", "请填写化学式系统或元素列表")
            return None, None, None, None

        return elements, chemsys, num_elements, is_stable

    def start_search(self):
        elements, chemsys, num_elements, is_stable = self._prepare_search_params()
        if elements is None and chemsys is None:
            return

        source = self.source_var.get()
        # 检查对应 API Key
        if source == "Materials Project" and not pull.get_api_key():
            messagebox.showerror("错误", "未设置 Materials Project API Key")
            return
        if source == "Materiae" and not get_materiae_api_key():
            messagebox.showerror("错误", "未设置 Materiae API Key")
            return

        self.status_var.set("正在搜索，请稍候...")
        self.clear_results()
        self.update()

        thread = threading.Thread(
            target=self._search_thread,
            args=(source, elements, chemsys, num_elements, is_stable),
            daemon=True
        )
        thread.start()

    def _search_thread(self, source, elements, chemsys, num_elements, is_stable):
        try:
            if source == "Materials Project":
                db = MaterialsProjectDB()
                results = db.search(chemsys=chemsys, elements=elements, limit=100)
            else:  # Materiae
                db = MateriaeDB()
                # Materiae 不支持 num_elements 和 is_stable，忽略
                results = db.search(chemsys=chemsys, elements=elements, limit=100)
        except Exception as e:
            import traceback
            err_msg = traceback.format_exc()
            print(err_msg)
            self.after(0, lambda: messagebox.showerror("搜索错误", f"API 调用失败：{str(e)}"))
            self.after(0, lambda: self.status_var.set("搜索失败"))
            return

        self.after(0, lambda: self._display_results(results))

    def _display_results(self, results):
        self.search_results = results
        self.tree.delete(*self.tree.get_children())
        if not results:
            self.status_var.set("未找到匹配的材料，请调整搜索条件。")
            self.tree.insert("", "end", values=("无结果", "——", "——"))
        else:
            for item in results:
                e_form = item.get("formation_energy_per_atom")
                e_form_str = f"{e_form:.3f}" if e_form is not None else "N/A"
                self.tree.insert("", "end", values=(item["material_id"], item["formula"], e_form_str))
            self.status_var.set(f"搜索完成，共 {len(results)} 条结果。双击条目查看结构。")

    def clear_results(self):
        self.tree.delete(*self.tree.get_children())
        self.search_results.clear()
        self.status_var.set("结果已清空")

    def on_item_double_click(self, event):
        selection = self.tree.selection()
        if not selection:
            return
        index = self.tree.index(selection[0])
        material_data = self.search_results[index]
        source = material_data.get("source", "mp")

        # 若结果中已包含 structure，直接使用；否则从数据库获取
        if "structure" in material_data and material_data["structure"] is not None:
            structure = material_data["structure"]
        else:
            try:
                if source == "mp":
                    # Materials Project 结果中自带 structure，若没有则通过 API 获取
                    from mp_api.client import MPRester
                    api_key = pull.get_api_key()
                    with MPRester(api_key) as mpr:
                        doc = mpr.materials.get_data_by_id(material_data["material_id"], fields=["structure"])
                        structure = doc.structure
                else:
                    db = MateriaeDB()
                    structure = db.get_structure(material_data["material_id"])
            except Exception as e:
                messagebox.showerror("错误", f"获取结构失败：{e}")
                return

        title = f"{material_data['material_id']} : {material_data['formula']}"
        self.after(10, lambda: plot_structure(structure, title, show_bonds=True))


# ========== 主窗口 ==========
class MainApp:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title("晶体结构查看器")
        self.root.geometry("350x250")
        self.root.resizable(False, False)

        ttk.Label(self.root, text="晶体结构查看器", font=("Microsoft YaHei", 14)).pack(pady=20)

        ttk.Button(self.root, text="打开本地 CIF 文件", command=self.open_local_file,
                   width=25).pack(pady=5)
        ttk.Button(self.root, text="在线搜索", command=self.open_search_window,
                   width=25).pack(pady=5)
        ttk.Button(self.root, text="API 设置", command=self.open_settings_window,
                   width=25).pack(pady=5)
        ttk.Button(self.root, text="退出", command=self.root.quit, width=25).pack(pady=5)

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

    def open_settings_window(self):
        SettingsWindow(self.root)

    def run(self):
        self.root.mainloop()


if __name__ == "__main__":
    app = MainApp()
    app.run()