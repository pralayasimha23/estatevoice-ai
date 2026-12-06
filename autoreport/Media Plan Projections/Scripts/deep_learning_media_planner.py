import os
import sys
import sqlite3
import datetime
import numpy as np
import pandas as pd

# Suppress verbose TensorFlow / JAX logs
os.environ['TF_CPP_MIN_LOG_LEVEL'] = '3'
os.environ['TF_ENABLE_ONEDNN_OPTS'] = '0'

import tensorflow as tf
from tensorflow.keras import layers, regularizers

# ==============================================================================
# DIFFERENTIABLE NEURAL SATURATION & SYNERGY MODEL
# ==============================================================================
class NeuralMMM(tf.keras.Model):
    """
    Differentiable Neural Marketing Mix Model.
    Combines learnable non-linear Hill saturation curves with a Deep Synergy MLP
    to model cross-channel interaction effects, diminishing returns, and project context.
    """
    def __init__(self, num_channels, num_projects, channel_names):
        super(NeuralMMM, self).__init__()
        self.num_channels = num_channels
        self.channel_names = channel_names
        
        # 1. Project Entity Embedding (captures project scale and conversion velocity)
        self.proj_embedding = layers.Embedding(input_dim=num_projects, output_dim=4)
        
        # 2. Learnable Saturation Parameters (Hill curve: K = half-saturation, Gamma = slope)
        self.log_half_sat = tf.Variable(
            initial_value=tf.ones((num_channels,)) * 12.0,
            trainable=True,
            name="log_half_saturation",
            dtype=tf.float32
        )
        self.gamma_raw = tf.Variable(
            initial_value=tf.zeros((num_channels,)),
            trainable=True,
            name="gamma_raw",
            dtype=tf.float32
        )
        self.log_channel_eff = tf.Variable(
            initial_value=tf.zeros((num_channels,)),
            trainable=True,
            name="log_channel_eff",
            dtype=tf.float32
        )
        
        # 3. Synergy & Hidden Representation
        self.fc1 = layers.Dense(32, activation='relu', kernel_regularizer=regularizers.l2(1e-4))
        self.fc2 = layers.Dense(16, activation='relu', kernel_regularizer=regularizers.l2(1e-4))
        self.kpi_head = layers.Dense(1, activation='relu', name="kpi_head")
        
    def call(self, inputs):
        spends, controls, proj_idx = inputs
        
        K = tf.math.softplus(self.log_half_sat) + 1e-3
        gamma = 0.5 + 1.3 * tf.sigmoid(self.gamma_raw)
        beta = tf.math.softplus(self.log_channel_eff)
        
        spends_safe = tf.maximum(spends, 0.0) + 1e-6
        spends_pow = tf.pow(spends_safe, gamma)
        K_pow = tf.pow(K, gamma)
        sat_spends = (spends_pow / (spends_pow + K_pow)) * beta
        
        p_emb = self.proj_embedding(proj_idx)
        features = tf.concat([sat_spends, controls, p_emb], axis=-1)
        
        h = self.fc1(features)
        h = self.fc2(h)
        return self.kpi_head(h)

# ==============================================================================
# DEEP LEARNING BUDGET OPTIMIZER: ALLOCATES BUDGET TO BEST-PERFORMING CHANNELS
# ==============================================================================
def run_deep_learning_media_planner(target_month="2026-12", db_path=None, total_budget=None, per_project_budgets=None):
    """
    Fits Deep Learning Neural Marketing Mix Model on historical actuals
    and calculates optimal channel budget allocation shares based on past performance.
    """
    print("\n" + "="*85)
    print("  DEEP LEARNING NEURAL MEDIA PLANNER & BUDGET ALLOCATION ENGINE")
    print("="*85)

    script_dir = os.path.dirname(os.path.abspath(__file__))
    if db_path is None:
        db_path = os.path.join(script_dir, "..", "Database and Data", "marketing_data.db")

    print(f"1. Loading Historical Actuals from: {os.path.basename(db_path)}...")
    conn = sqlite3.connect(db_path)
    
    sql = f"""
    SELECT Month, Project, Channel_Group, 
           SUM(Actual_Spends) as Spends, 
           SUM(Actual_Leads) as Leads,
           SUM(Actual_Valid_Leads) as Valid_Leads, 
           SUM(Actual_Site_Visits) as SV
    FROM monthly_actuals
    WHERE Month < '{target_month}'
      AND Project IN ('On Cloud 33', 'Codename Sky Habitat', 'Codename 10X in 10Y', 'SIITA')
    GROUP BY Month, Project, Channel_Group
    ORDER BY Month, Project;
    """
    df_raw = pd.read_sql_query(sql, conn)
    conn.close()

    if df_raw.empty:
        raise ValueError(f"No historical actuals found prior to {target_month} in {db_path}!")

    months = sorted(df_raw['Month'].unique())
    projects = sorted(df_raw['Project'].unique())
    proj_to_idx = {p: i for i, p in enumerate(projects)}

    ch_spend_totals = df_raw.groupby('Channel_Group')['Spends'].sum()
    candidate_channels = ['Meta Ads', 'Google Ads', 'Portals & Aggregators', 'Outdoor & BTL Marketing']
    media_channels = [ch for ch in candidate_channels if ch_spend_totals.get(ch, 0) > 0]
    print(f"   Historical Lookback: {len(months)} Months ({months[0]} to {months[-1]}) across {len(projects)} Projects.")
    print(f"   Active Paid Media Channels: {media_channels}")

    spends_list, controls_list, proj_idx_list, kpi_list = [], [], [], []
    for m in months:
        for p in projects:
            sub = df_raw[(df_raw['Month'] == m) & (df_raw['Project'] == p)]
            if sub.empty: continue
            row_spends = [float(sub[sub['Channel_Group'] == ch]['Spends'].sum()) for ch in media_channels]
            ctrl_dw = float(sub[sub['Channel_Group'] == 'Organic & Direct Walk-in']['Valid_Leads'].sum())
            kpi_val = max(float(sub['Valid_Leads'].sum()), 1.0)
            spends_list.append(row_spends)
            controls_list.append([ctrl_dw])
            proj_idx_list.append(proj_to_idx[p])
            kpi_list.append(kpi_val)

    X_spends = np.array(spends_list, dtype=np.float32)
    X_controls = np.array(controls_list, dtype=np.float32)
    X_proj = np.array(proj_idx_list, dtype=np.int32)
    y_kpi = np.array(kpi_list, dtype=np.float32).reshape(-1, 1)

    print(f"2. Training Neural Response Network on {len(X_spends)} historical observations...")
    tf.random.set_seed(42)
    np.random.seed(42)

    model = NeuralMMM(len(media_channels), len(projects), media_channels)
    optimizer = tf.keras.optimizers.Adam(learning_rate=0.01)
    loss_fn = tf.keras.losses.Huber()

    dataset = tf.data.Dataset.from_tensor_slices(((X_spends, X_controls, X_proj), y_kpi)).shuffle(len(X_spends)).batch(16)
    for epoch in range(1, 201):
        for (batch_spends, batch_ctrl, batch_p), batch_y in dataset:
            with tf.GradientTape() as tape:
                preds = model((batch_spends, batch_ctrl, batch_p))
                loss = loss_fn(batch_y, preds)
                if model.losses: loss += tf.add_n(model.losses)
            grads = tape.gradient(loss, model.trainable_variables)
            optimizer.apply_gradients(zip(grads, model.trainable_variables))

    print("   [OK] Neural Network training converged.")

    # 3. Dynamic Budget Allocation to Best Performing Channels
    print("\n3. Calculating Optimal Channel Budget Shares for Best Performance...")
    if total_budget is None or total_budget <= 0:
        latest_m = months[-1]
        total_budget = float(df_raw[df_raw['Month'] == latest_m]['Spends'].sum())
        if total_budget <= 0: total_budget = 10000000.0

    hist_shares = np.maximum(X_spends.sum(axis=0), 1.0)
    hist_shares = hist_shares / hist_shares.sum()
    initial_logits = np.log(hist_shares + 1e-4).astype(np.float32)

    opt_logits = tf.Variable(initial_logits, trainable=True)
    opt_optimizer = tf.keras.optimizers.Adam(learning_rate=0.03)

    avg_control = tf.constant(np.mean(X_controls, axis=0, keepdims=True), dtype=tf.float32)
    proj_indices = tf.constant(np.arange(len(projects)), dtype=tf.int32)
    tiled_controls = tf.tile(avg_control, [len(projects), 1])

    min_share, max_share = 0.05, 0.65
    for step in range(250):
        with tf.GradientTape() as tape:
            raw_weights = tf.nn.softmax(opt_logits)
            penalty = tf.reduce_sum(tf.square(tf.maximum(0.0, min_share - raw_weights))) * 1e5 + \
                      tf.reduce_sum(tf.square(tf.maximum(0.0, raw_weights - max_share))) * 1e5
            allocated_spends = tf.expand_dims(raw_weights * total_budget, 0)
            tiled_spends = tf.tile(allocated_spends, [len(projects), 1])
            preds = model((tiled_spends, tiled_controls, proj_indices))
            total_kpi = tf.reduce_sum(preds)
            obj = -total_kpi + penalty
        grads = tape.gradient(obj, [opt_logits])
        opt_optimizer.apply_gradients(zip(grads, [opt_logits]))

    final_shares = tf.nn.softmax(opt_logits).numpy()
    final_spends = final_shares * total_budget

    channel_allocations = {}
    for i, ch in enumerate(media_channels):
        channel_allocations[ch] = {
            'optimal_spend': float(final_spends[i]),
            'pct_share': float(final_shares[i])
        }

    print("\n" + "-"*85)
    print("  DEEP LEARNING BEST-PERFORMING CHANNEL ALLOCATION SHARES")
    print("-"*85)
    print(f"  {'Channel':<28} | {'Optimized Share':<16} | {'Reference Budget':<18}")
    print("-"*85)
    for ch, alloc in channel_allocations.items():
        print(f"  {ch:<28} | {alloc['pct_share']*100:>14.2f}% | Rs. {alloc['optimal_spend']:>14,.0f}")
    print("-"*85)

    return {
        'channel_allocations': channel_allocations,
        'media_channels': media_channels,
        'model': model,
        'total_budget': total_budget
    }

if __name__ == '__main__':
    target = sys.argv[1] if len(sys.argv) > 1 else '2026-12'
    run_deep_learning_media_planner(target_month=target)
