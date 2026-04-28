"""
TCP Congestion Control and Flow Control Simulation
CSE 3231 - Spring 2026
Demonstrates: Slow Start, Congestion Avoidance, Fast Retransmit,
              Fast Recovery, and Receiver-side Flow Control (rwnd)
"""

import random
import sys

# ─── ANSI colours ────────────────────────────────────────────────────────────
RESET  = "\033[0m"
BOLD   = "\033[1m"
CYAN   = "\033[96m"
GREEN  = "\033[92m"
YELLOW = "\033[93m"
RED    = "\033[91m"
MAGENTA= "\033[95m"
BLUE   = "\033[94m"
GREY   = "\033[90m"

# ─── Configuration ────────────────────────────────────────────────────────────
MAX_SEGMENTS    = 60        # total segments the sender wants to transmit
MSS             = 1         # maximum segment size (1 = 1 segment unit)
INITIAL_SSTHRESH= 16        # initial slow-start threshold
RECEIVER_BUFFER = 30        # receiver buffer size (rwnd ceiling)
LOSS_PROBABILITY= 0.08      # 8% random loss probability per RTT evaluation
TRIPLE_DUP_PROB = 0.12      # probability that a loss triggers triple-dup ACK
SEED            = 44

random.seed(SEED)

# ─── State ────────────────────────────────────────────────────────────────────
cwnd        = 1.0           # congestion window (segments)
ssthresh    = INITIAL_SSTHRESH
rwnd        = RECEIVER_BUFFER   # receiver advertised window (flow control)
sent_total  = 0             # segments acknowledged so far
rtt         = 0             # round-trip number
phase       = "Slow Start"

# Statistics
stats = {
    "slow_start_rtts":        0,
    "cong_avoid_rtts":        0,
    "timeouts":               0,
    "triple_dup_acks":        0,
    "fast_recovery_rtts":     0,
    "flow_ctrl_reductions":   0,
}

history = []   # list of dicts for summary table

# ─── Helpers ─────────────────────────────────────────────────────────────────

def bar(value, max_val=40, char="█", colour=GREEN):
    filled = int(round(value / max_val * 30))
    filled = min(filled, 30)
    return colour + char * filled + GREY + "░" * (30 - filled) + RESET

def phase_colour(p):
    if p == "Slow Start":       return CYAN
    if p == "Congestion Avoid": return GREEN
    if p == "Fast Recovery":    return MAGENTA
    if p == "Timeout":          return RED
    return RESET

def print_header():
    print(BOLD + "=" * 78 + RESET)
    print(BOLD + " TCP Congestion Control & Flow Control Simulation — CSE 3231" + RESET)
    print(BOLD + "=" * 78 + RESET)
    print(f"  Segments to send : {MAX_SEGMENTS}")
    print(f"  Initial ssthresh : {INITIAL_SSTHRESH}")
    print(f"  Receiver buffer  : {RECEIVER_BUFFER} (rwnd)")
    print(f"  Loss probability : {LOSS_PROBABILITY*100:.0f}%")
    print(BOLD + "-" * 78 + RESET)
    print(f"  {'RTT':>4}  {'Phase':<18} {'cwnd':>6} {'ssthresh':>9} "
          f"{'rwnd':>6} {'eff_wnd':>8} {'sent':>6}  Window Bar")
    print(BOLD + "-" * 78 + RESET)

def simulate_rwnd(rtt_num):
    """Simulate receiver buffer pressure — rwnd shrinks then recovers."""
    global rwnd
    # Receiver occasionally fills up (e.g., slow application)
    if rtt_num % 15 == 0 and rtt_num > 0:
        reduction = random.randint(5, 15)
        rwnd = max(1, rwnd - reduction)
        stats["flow_ctrl_reductions"] += 1
    else:
        # Receiver drains buffer; rwnd grows back toward max
        rwnd = min(RECEIVER_BUFFER, rwnd + 3)
    return rwnd

def print_rtt(rtt_num, phase_name, cwnd_val, ssth, rwnd_val, eff, sent, event=""):
    pc = phase_colour(phase_name)
    eff_bar = bar(eff, max_val=RECEIVER_BUFFER)
    event_str = f"  ← {event}" if event else ""
    print(f"  {rtt_num:>4}  {pc}{phase_name:<18}{RESET} {cwnd_val:>6.1f} "
          f"{ssth:>9}  {rwnd_val:>5}  {eff:>7.1f}  {sent:>5}  {eff_bar}{event_str}")

# ─── Main simulation loop ─────────────────────────────────────────────────────

def run():
    global cwnd, ssthresh, rwnd, sent_total, rtt, phase

    print_header()

    while sent_total < MAX_SEGMENTS:
        rtt += 1

        # ── Flow control: update rwnd ──────────────────────────────────────
        rwnd = simulate_rwnd(rtt)

        # ── Effective window = min(cwnd, rwnd) ────────────────────────────
        eff_wnd = min(cwnd, rwnd)
        segments_this_rtt = min(max(1, int(eff_wnd)), MAX_SEGMENTS - sent_total)

        # ── Determine phase label ─────────────────────────────────────────
        if cwnd < ssthresh:
            phase = "Slow Start"
        else:
            phase = "Congestion Avoid"

        # ── Simulate loss ─────────────────────────────────────────────────
        loss_event = random.random() < LOSS_PROBABILITY
        triple_dup  = loss_event and (random.random() < TRIPLE_DUP_PROB)
        timeout     = loss_event and not triple_dup

        event_label = ""

        if timeout:
            # ── Timeout: reset cwnd to 1, halve ssthresh ─────────────────
            event_label = f"{RED}TIMEOUT{RESET}"
            stats["timeouts"] += 1
            ssthresh = max(int(cwnd / 2), 1)
            sent_total += max(1, segments_this_rtt // 2)  # partial delivery
            print_rtt(rtt, "Timeout", cwnd, ssthresh, rwnd, eff_wnd,
                      sent_total, event_label)
            history.append(dict(rtt=rtt, phase="Timeout", cwnd=cwnd,
                                ssthresh=ssthresh, rwnd=rwnd, event="Timeout"))
            cwnd = 1.0
            phase = "Slow Start"
            stats["slow_start_rtts"] += 1

        elif triple_dup:
            # ── Triple Dup ACK: Fast Retransmit → Fast Recovery ───────────
            event_label = f"{MAGENTA}3-DUP ACK{RESET}"
            stats["triple_dup_acks"] += 1
            ssthresh = max(int(cwnd / 2), 1)
            cwnd_before = cwnd
            cwnd = float(ssthresh) + 3   # inflate by 3 (3 dup ACKs received)
            sent_total += max(1, segments_this_rtt // 2)
            print_rtt(rtt, "Fast Recovery", cwnd_before, ssthresh, rwnd,
                      eff_wnd, sent_total, event_label)
            history.append(dict(rtt=rtt, phase="Fast Recovery", cwnd=cwnd_before,
                                ssthresh=ssthresh, rwnd=rwnd, event="3-DUP ACK"))
            stats["fast_recovery_rtts"] += 1
            # Next RTT will continue in Congestion Avoidance from ssthresh

        else:
            # ── Normal delivery ───────────────────────────────────────────
            sent_total += segments_this_rtt
            sent_total  = min(sent_total, MAX_SEGMENTS)

            # Flow control event label
            if rwnd < cwnd:
                event_label = f"{YELLOW}rwnd limits window{RESET}"

            print_rtt(rtt, phase, cwnd, ssthresh, rwnd, eff_wnd,
                      sent_total, event_label)
            history.append(dict(rtt=rtt, phase=phase, cwnd=cwnd,
                                ssthresh=ssthresh, rwnd=rwnd, event=event_label))

            # ── Window growth ─────────────────────────────────────────────
            if phase == "Slow Start":
                cwnd = min(cwnd * 2, ssthresh)      # double each RTT
                stats["slow_start_rtts"] += 1
            elif phase == "Congestion Avoid":
                cwnd += MSS                          # +1 MSS per RTT
                stats["cong_avoid_rtts"] += 1
            elif phase == "Fast Recovery":
                cwnd = float(ssthresh)              # deflate to ssthresh
                stats["cong_avoid_rtts"] += 1

        # Safety cap
        cwnd = min(cwnd, rwnd, 50)

    # ── Final summary ──────────────────────────────────────────────────────
    print(BOLD + "=" * 78 + RESET)
    print(BOLD + f"  Simulation complete in {rtt} RTTs — all {MAX_SEGMENTS} segments delivered." + RESET)
    print(BOLD + "=" * 78 + RESET)
    print()
    print(BOLD + "  STATISTICS" + RESET)
    print(f"  {'Total RTTs':<30}: {rtt}")
    print(f"  {'Slow Start RTTs':<30}: {stats['slow_start_rtts']}")
    print(f"  {'Congestion Avoidance RTTs':<30}: {stats['cong_avoid_rtts']}")
    print(f"  {'Fast Recovery RTTs':<30}: {stats['fast_recovery_rtts']}")
    print(f"  {'Timeouts':<30}: {stats['timeouts']}")
    print(f"  {'Triple Dup ACK events':<30}: {stats['triple_dup_acks']}")
    print(f"  {'Flow control reductions':<30}: {stats['flow_ctrl_reductions']}")
    print(BOLD + "=" * 78 + RESET)
    print()
    print(BOLD + "  KEY:  cwnd=congestion window  ssthresh=slow-start threshold" + RESET)
    print(       "        rwnd=receiver advertised window  eff_wnd=min(cwnd,rwnd)" + RESET)
    print(       "        Window Bar shows eff_wnd relative to receiver buffer capacity" + RESET)
    print(BOLD + "=" * 78 + RESET)

if __name__ == "__main__":
    run()
