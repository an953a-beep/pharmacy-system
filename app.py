import streamlit as st
import pandas as pd
import pulp
import calendar
from datetime import datetime, date
import io

st.set_page_config(page_title="藥局三店聯合戰情室", layout="wide")

# --- 1. 店鋪與人員配置 ---
STORES = {
    "有為藥局 (A店)": {"P": ["宋", "邱"], "A": ["紀", "安", "張"]},
    "美鄰藥局 (B店)": {"P": ["湘", "芷"], "A": ["莊"]},
    "惠鴻藥局 (C店)": {"P": ["馨"], "A": ["惠", "穎"]}
}

st.title("🛡️ 藥局負責人 - 三店聯合戰情管理系統")
st.write("一次檢視：有為、美鄰、惠鴻 | 40小時工時管制")
st.markdown("---")

# --- 2. 管理面板 ---
with st.sidebar:
    st.header("📊 全域控制")
    year = st.selectbox("年份", [2026, 2027], index=0)
    month = st.selectbox("月份", range(1, 13), index=datetime.today().month - 1)
    p_wage = st.number_input("藥師時薪", value=600)
    a_wage = st.number_input("助理時薪", value=220)

num_days = calendar.monthrange(year, month)[1]

# --- 3. 員工自主預假 (摺疊區) ---
leave_data = {}
with st.expander("📝 員工預假登記 (點擊展開)", expanded=False):
    for store_name, staff in STORES.items():
        all_s = staff["P"] + staff["A"]
        st.write(f"**{store_name}**")
        cols = st.columns(len(all_s))
        for i, emp in enumerate(all_s):
            with cols[i]:
                d_off = st.multiselect(f"{emp} 休", range(1, num_days+1), key=f"d_{emp}")
                leave_data[emp] = d_off

# --- 4. 排班引擎 ---
def solve_store(store_name, p_list, a_list, year, month):
    n_days = calendar.monthrange(year, month)[1]
    all_s = p_list + a_list
    prob = pulp.LpProblem(f"S_{store_name}", pulp.LpMinimize)
    x = pulp.LpVariable.dicts("s", (all_s, range(n_days), ["早", "晚"]), cat="Binary")
    v_p = pulp.LpVariable.dicts("v_p", (range(n_days), ["早", "晚"]), cat="Binary")
    v_a = pulp.LpVariable.dicts("v_a", (range(n_days), ["早", "晚"]), cat="Binary")
    
    prob += pulp.lpSum([v_p[d][s] + v_a[d][s] for d in range(n_days) for s in ["早", "晚"]]) * 1000
    for e in all_s:
        for d in range(n_days):
            prob += pulp.lpSum([x[e][d][s] for s in ["早", "晚"]]) <= 1
            if (d + 1) in leave_data.get(e, []):
                prob += pulp.lpSum([x[e][d][s] for s in ["早", "晚"]]) == 0
        for d in range(n_days - 6):
            prob += pulp.lpSum([x[e][i][s] for i in range(d, d+7) for s in ["早", "晚"]]) <= 5
    for d in range(n_days):
        for s in ["早", "晚"]:
            prob += pulp.lpSum([x[e][d][s] for e in p_list]) + v_p[d][s] == 1
            prob += pulp.lpSum([x[e][d][s] for e in a_list]) + v_a[d][s] == 1
    prob.solve(pulp.PULP_CBC_CMD(msg=0))
    return x

# 樣式修正函數
def style_vacancy(val):
    return 'background-color: #ffebed; color: #c0392b; font-weight: bold' if '⚠️ 缺' in str(val) else ''

# --- 5. 執行與「一次檢視」呈現 ---
if st.button("🚀 生成三店聯合班表"):
    all_dfs = {}
    total_stats = []

    # 計算三店班表
    for store_name, staff in STORES.items():
        x = solve_store(store_name, staff["P"], staff["A"], year, month)
        res = []
        for d in range(1, num_days + 1):
            curr_date = date(year, month, d)
            row = {"日期": f"{d:02d} ({['一','二','三','四','五','六','日'][curr_date.weekday()]})"}
            for s in ["早", "晚"]:
                assigned = "⚠️ 缺"
                for e in staff["P"] + staff["A"]:
                    if pulp.value(x[e][d-1][s]) == 1:
                        assigned = e
                        total_stats.append({"店鋪": store_name, "員工": e, "工時": 8})
                row[f"{s}"] = assigned
            res.append(row)
        all_dfs[store_name] = pd.DataFrame(res).set_index("日期")

    # --- 關鍵：一次檢視三家店 ---
    st.subheader("📊 三店聯合戰情牆 (全視角檢視)")
    
    # 建立三個大直欄
    v_cols = st.columns(3)
    for i, (store_name, df) in enumerate(all_dfs.items()):
        with v_cols[i]:
            st.markdown(f"#### 🏥 {store_name}")
            # 套用樣式並顯示
            st.dataframe(df.style.applymap(style_vacancy), use_container_width=True, height=600)

    # --- 財務與工時彙整 ---
    st.divider()
    st.subheader("💰 三店人力成本彙整報表")
    if total_stats:
        summary_df = pd.DataFrame(total_stats)
        final_salary = summary_df.groupby(["店鋪", "員工"]).sum().reset_index()
        final_salary["薪資預估"] = final_salary.apply(lambda r: r["工時"] * (p_wage if "藥師" in str(r["員工"]) or r["員工"] in ["宋","邱","湘","芷","馨","安"] else a_wage), axis=1)
        
        st.table(final_salary)

        # 導出功能
        output = io.BytesIO()
        with pd.ExcelWriter(output, engine='xlsxwriter') as writer:
            for name, df in all_dfs.items():
                df.to_excel(writer, sheet_name=name[:3]) # Excel 工作表名稱限制
        st.download_button("📥 下載三店聯合 Excel 報表", output, file_name=f"藥局總班表_{month}月.xlsx")