import socket
import numpy as np
import matplotlib.pyplot as plt

ESP_IP   = "10.213.49.89"   # ⬅️ ESP8266 IP from Serial Monitor
ESP_PORT = 4211

sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
sock.bind(("0.0.0.0", 4210))
sock.settimeout(10)

print("Sending START...")
sock.sendto("START".encode(), (ESP_IP, ESP_PORT))

timestamps    = []
ax_raw        = []
ax_filtered   = []
proc_times    = []
elapsed_times = []

print("Receiving X axis data from ESP8266...")

while True:
    try:
        data, addr = sock.recvfrom(1024)
        raw = data.decode()

        if raw == "END":
            print(f"Done! {len(timestamps)} samples received.")
            break

        t, ax_r, ax_f, proc_us, total_us = raw.split(",")

        timestamps.append(float(t) / 1000)
        ax_raw.append(float(ax_r))
        ax_filtered.append(float(ax_f))
        proc_times.append(float(proc_us) / 1000)
        elapsed_times.append(float(total_us) / 1000)

        print(f"t={float(t)/1000:.2f}s  "
              f"ax_raw={float(ax_r):.4f}  "
              f"ax_filtered={float(ax_f):.4f}  "
              f"proc={float(proc_us)}us  "
              f"elapsed={float(total_us)/1000:.2f}ms")

    except socket.timeout:
        print("Timeout!")
        break

sock.close()

# ✅ Normalize timestamps to start from 0
if timestamps:
    t0         = timestamps[0]
    timestamps = [t - t0 for t in timestamps]

# ─── Stats ────────────────────────────────────────────────
avg_proc      = np.mean(proc_times)
max_proc      = np.max(proc_times)
min_proc      = np.min(proc_times)
total_elapsed = elapsed_times[-1]

print(f"\n── X Axis Processing Stats (on ESP8266) ──")
print(f"Average per sample : {avg_proc:.4f} ms")
print(f"Min per sample     : {min_proc:.4f} ms")
print(f"Max per sample     : {max_proc:.4f} ms")
print(f"Total elapsed      : {total_elapsed:.2f} ms")
print(f"Samples            : {len(timestamps)}")

# ─── Plot ─────────────────────────────────────────────────
fig, axes = plt.subplots(4, 1, figsize=(12, 13))

# Plot 1: X axis raw vs filtered
axes[0].plot(timestamps, ax_raw,      color="tomato",    linewidth=1.0,
             alpha=0.7, label="X Raw")
axes[0].plot(timestamps, ax_filtered, color="royalblue", linewidth=2.0,
             label="X Filtered (Particle Filter, 1000 particles)")
axes[0].set_title("MPU6050 Accelerometer X — Raw vs Filtered (Edge Computing)")
axes[0].set_xlabel("Time (s)")
axes[0].set_ylabel("Acceleration (m/s²)")
axes[0].legend()
axes[0].grid(True)

# Plot 2: residual
residual = np.array(ax_raw) - np.array(ax_filtered)
axes[1].plot(timestamps, residual, color="gray", linewidth=1.0, label="Residual (X)")
axes[1].axhline(0, color="black", linewidth=0.8, linestyle="--")
axes[1].set_title("Residual — X Axis (Noise Removed)")
axes[1].set_xlabel("Time (s)")
axes[1].set_ylabel("Acceleration (m/s²)")
axes[1].legend()
axes[1].grid(True)

# Plot 3: processing time per sample
axes[2].plot(timestamps, proc_times, color="darkorange", linewidth=1.2,
             label="Per sample")
axes[2].axhline(avg_proc, color="black", linewidth=1.0, linestyle="--",
                label=f"Average: {avg_proc:.4f} ms")
axes[2].set_title("ESP8266 Particle Filter Processing Time per Sample")
axes[2].set_xlabel("Time (s)")
axes[2].set_ylabel("Time (ms)")
axes[2].legend()
axes[2].grid(True)

# Plot 4: cumulative elapsed time
axes[3].plot(timestamps, elapsed_times, color="mediumseagreen", linewidth=1.5,
             label="Cumulative elapsed filter time")
axes[3].set_title("Cumulative Filter Elapsed Time on ESP8266")
axes[3].set_xlabel("Time (s)")
axes[3].set_ylabel("Elapsed (ms)")
axes[3].legend()
axes[3].grid(True)

# Annotation
fig.text(0.99, 0.01,
         f"Edge: ESP8266  |  Axis: X only  |  Particles: 1000  |  "
         f"Avg: {avg_proc:.4f} ms/sample  |  "
         f"Total elapsed: {total_elapsed:.2f} ms  |  "
         f"Samples: {len(timestamps)}",
         ha="right", va="bottom", fontsize=8, color="dimgray")

plt.tight_layout()
plt.savefig("edge_particle_filter_x.png", dpi=150)
plt.show()
print("Plot saved as edge_particle_filter_x.png")
