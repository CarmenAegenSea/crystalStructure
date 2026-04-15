# pull.py
import os
import csv
import json
import sys
import logging

#==========处理打包后的输出流问题==========
if getattr(sys, 'frozen', False):
    class NullWriter:
        def write(self, s): pass
        def flush(self): pass
    sys.stdout = NullWriter()
    sys.stderr = NullWriter()

logging.getLogger("mp_api.client").setLevel(logging.CRITICAL)
logging.getLogger("tqdm").setLevel(logging.CRITICAL)

from mp_api.client import MPRester
from pymatgen.io.cif import CifWriter

#==========配置文件路径（适配打包环境）==========
if getattr(sys, 'frozen', False):
    BASE_DIR = os.path.dirname(sys.executable)
else:
    BASE_DIR = os.path.dirname(__file__)

CONFIG_FILE = os.path.join(BASE_DIR, "config.json")
SAVE_DIR = os.path.join(BASE_DIR, "data", "catalysis")

#从配置文件读取Materials Project API Key
def get_api_key():
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, 'r', encoding='utf-8') as f:
                config = json.load(f)
                return config.get('mp_api_key')
        except:
            return None
    return None

#保存Materials Project API Key 到配置文件
def save_api_key(api_key):
    config = {}
    if os.path.exists(CONFIG_FILE):
        with open(CONFIG_FILE, 'r', encoding='utf-8') as f:
            config = json.load(f)
    config['mp_api_key'] = api_key
    with open(CONFIG_FILE, 'w', encoding='utf-8') as f:
        json.dump(config, f, indent=4)

#==========核心搜索函数==========
def search_materials(elements=None, chemsys=None, num_elements=None,
                     is_stable=True, limit=50):
    
    api_key = get_api_key()
    if not api_key:
        raise ValueError("未设置 Materials Project API Key，请先在设置中配置。")

    params = {"is_stable": is_stable}
    if elements:
        params["elements"] = elements
    if chemsys:
        params["chemsys"] = chemsys
    if num_elements:
        params["num_elements"] = num_elements

    docs = []
    try:
        with MPRester(api_key) as mpr:
            results = mpr.materials.summary.search(
                **params,
                fields=["material_id", "structure", "formation_energy_per_atom", "band_gap"]
            )
            for doc in results[:limit]:
                docs.append({
                    "material_id": str(doc.material_id),
                    "structure": doc.structure,
                    "formula": doc.structure.composition.reduced_formula,
                    "formation_energy_per_atom": doc.formation_energy_per_atom,
                    "band_gap": doc.band_gap,
                    "source": "mp"
                })
    except Exception as e:
        raise e
    return docs


#==========批量下载函数==========
def run_batch_download(save_dir=SAVE_DIR):
    """执行预定义的批量下载任务，保存 CIF 和 id_prop.csv。"""
    api_key = get_api_key()
    if not api_key:
        raise ValueError("未设置 Materials Project API Key，请先在设置中配置。")

    search_tasks = []

    #基础过渡金属氧化物
    base_metals = ["Fe", "Mn", "Co", "Ni", "Cu", "Ti"]
    for metal in base_metals:
        search_tasks.append({
            "name": f"{metal}-O",
            "elements": [metal, "O"],
            "num_elements": (2, 3),
            "is_stable": True
        })

    #贵金属氧化物
    noble_metals = ["Pt", "Pd", "Rh", "Ru"]
    for metal in noble_metals:
        search_tasks.append({
            "name": f"{metal}-O",
            "elements": [metal, "O"],
            "num_elements": (2, 3),
            "is_stable": True
        })

    #钙钛矿体系
    perovskite_systems = [
        "La-Mn-O", "La-Co-O", "Sr-Ti-O", "Ba-Ti-O",
        "La-Fe-O", "La-Ni-O", "Ca-Ti-O", "Sr-Fe-O"
    ]
    for chemsys in perovskite_systems:
        search_tasks.append({
            "name": f"perovskite_{chemsys}",
            "chemsys": chemsys,
            "is_stable": True
        })

    #尖晶石体系
    spinel_systems = [
        "Co-Fe-O", "Ni-Fe-O", "Mn-Co-O", "Cu-Fe-O",
        "Zn-Fe-O", "Mg-Fe-O", "Ni-Mn-O"
    ]
    for chemsys in spinel_systems:
        search_tasks.append({
            "name": f"spinel_{chemsys}",
            "chemsys": chemsys,
            "is_stable": True
        })

    if not os.path.exists(save_dir):
        os.makedirs(save_dir)

    all_docs = []
    with MPRester(api_key) as mpr:
        for task in search_tasks:
            print(f"正在抓取: {task['name']} ...")
            params = {"is_stable": task["is_stable"]}
            if "elements" in task:
                params["elements"] = task["elements"]
            if "num_elements" in task:
                params["num_elements"] = task["num_elements"]
            if "chemsys" in task:
                params["chemsys"] = task["chemsys"]

            try:
                docs = mpr.materials.summary.search(
                    **params,
                    fields=["material_id", "structure", "formation_energy_per_atom", "band_gap"]
                )
                print(f"  找到 {len(docs)} 个材料")
                all_docs.extend(docs)
            except Exception as e:
                print(f"  错误: {e}")
                continue

    unique_docs = {doc.material_id: doc for doc in all_docs}.values()
    print(f"\n总计找到 {len(unique_docs)} 个唯一材料，开始保存...")

    id_prop_data = []
    for doc in unique_docs:
        mp_id = str(doc.material_id)
        cw = CifWriter(doc.structure)
        cw.write_file(os.path.join(save_dir, f"{mp_id}.cif"))
        id_prop_data.append([mp_id, doc.formation_energy_per_atom])

    csv_path = os.path.join(save_dir, "id_prop.csv")
    with open(csv_path, "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["material_id", "formation_energy_per_atom"])
        writer.writerows(id_prop_data)

    print(f"任务完成！共保存 {len(id_prop_data)} 组数据至: {save_dir}")


if __name__ == "__main__":
    run_batch_download()