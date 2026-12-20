`timescale 1ns / 1ps
// =============================================================================
// Module : oru_7p2x_axis_dma_top (v2.0.0 — Full 4-Plane O-RAN WG4 + 4096-FFT)
// Project: Option A (`open-6g-ai-oru-7p2x`) — Standards-Compliant O-RAN WG4
//          (`O-RAN.WG4.CUS.0-R004-v17.01` / `CONF.0-R004-v11.00`) Category-B &
//          AI-Native 6G FR3 Split-7.2x Digital O-RU Core
// Target : Real Digital AUP-ZU3 (AMD Zynq UltraScale+ XCZU3EG-2SFVC784E @ 150 MHz)
//
// Unified Dual-Mode 128-Bit AXI4-Stream Dispatcher:
//   1. Standards Wire-Format Mode (Auto-detected on IEEE 802.1Q VLAN `0x8100` +
//      O-RAN/PTP MAC OUI `00:0A:35` / `01:1B:19`):
//        - `0x88F7` S-Plane IEEE 1588v2 L2 PTP hardware timestamping + 96-bit
//          fractional-NCO PHC + ITU-T G.8275.1 holdover (`6 -> 7 -> 248 -> 6`).
//        - `0xAEFE / 0x02` C-Plane (`ST0`, `ST1` + Cat-B `ExtType=11`, `ST3 PRACH`),
//          DLM Early/On-Time/Late window enforcer, & 128-slot BRAM Grant Pacer.
//        - `0xAEFE / 0x00` DL U-Plane (`UNC16`, `BFP14`, `BFP9`, `MuLaw8`, `AI-FH4`)
//          multi-fragment MTU reassembler -> 4096-bin clear-on-read Resource Grid
//          -> Xilinx `xfft:9.1` (`4096-IFFT`) -> optional 24-Tap `WL-DVR24` GaN DPD
//          or hardware TX mute on Late/Absent/ST0/Inactive-TX symbols.
//        - `0xAEFE / 0x04` UL Low-PHY time-domain capture -> optional Conjugate I/Q
//          Whitener -> Xilinx `xfft:9.1` (`4096-FFT`) + `ST3 PRACH` peak detector.
//   2. Raw 1,032-Beat Split-7.2x Benchmark Mode (100% cycle- & bit-exact with v1.0):
//        - 8 C/M-Plane header beats + 1,024 payload beats (`4,096` complex Q2.13
//          samples @ `II = 1`) through Simulink HDL Coder `AI_ORU_7P2X_DUT`.
// =============================================================================

module oru_7p2x_axis_dma_top #(
    parameter integer C_S_AXI_ADDR_WIDTH = 8,
    parameter integer C_S_AXI_DATA_WIDTH = 32
)(
    input  wire                          aclk,
    input  wire                          aresetn,

    // AXI4-Stream Slave from ZynqMP AXI-DMA MM2S (128-bit @ 150 MHz = 19.2 Gbps)
    input  wire [127:0]                  s_axis_tdata,
    input  wire [15:0]                   s_axis_tkeep,
    input  wire                          s_axis_tvalid,
    output wire                          s_axis_tready,
    input  wire                          s_axis_tlast,

    // AXI4-Stream Master to ZynqMP AXI-DMA S2MM (128-bit @ 150 MHz = 19.2 Gbps)
    output wire [127:0]                  m_axis_tdata,
    output wire [15:0]                   m_axis_tkeep,
    output wire                          m_axis_tvalid,
    input  wire                          m_axis_tready,
    output wire                          m_axis_tlast,

    // AXI4-Stream Master/Slave Ports to Xilinx `xfft:9.1` (`4096-Point` IFFT/FFT)
    output wire [15:0]                   m_axis_fft_cfg_tdata,
    output wire                          m_axis_fft_cfg_tvalid,
    input  wire                          m_axis_fft_cfg_tready,

    output wire [31:0]                   m_axis_fft_in_tdata,
    output wire                          m_axis_fft_in_tvalid,
    input  wire                          m_axis_fft_in_tready,
    output wire                          m_axis_fft_in_tlast,

    input  wire [31:0]                   s_axis_fft_out_tdata,
    input  wire                          s_axis_fft_out_tvalid,
    output wire                          s_axis_fft_out_tready,
    input  wire                          s_axis_fft_out_tlast,

    // AXI4-Lite Slave O-RAN WG4 M-Plane / DLM / S-Plane / PM Register Bank
    input  wire [C_S_AXI_ADDR_WIDTH-1:0] S_AXI_AWADDR,
    input  wire                          S_AXI_AWVALID,
    output reg                           S_AXI_AWREADY,
    input  wire [C_S_AXI_DATA_WIDTH-1:0] S_AXI_WDATA,
    input  wire [3:0]                    S_AXI_WSTRB,
    input  wire                          S_AXI_WVALID,
    output reg                           S_AXI_WREADY,
    output wire [1:0]                    S_AXI_BRESP,
    output reg                           S_AXI_BVALID,
    input  wire                          S_AXI_BREADY,
    input  wire [C_S_AXI_ADDR_WIDTH-1:0] S_AXI_ARADDR,
    input  wire                          S_AXI_ARVALID,
    output reg                           S_AXI_ARREADY,
    output reg  [C_S_AXI_DATA_WIDTH-1:0] S_AXI_RDATA,
    output wire [1:0]                    S_AXI_RRESP,
    output reg                           S_AXI_RVALID,
    input  wire                          S_AXI_RREADY,

    output wire [3:0]                    pl_led
);

    assign S_AXI_BRESP  = 2'b00;
    assign S_AXI_RRESP  = 2'b00;
    assign m_axis_tkeep = 16'hFFFF;

    // -------------------------------------------------------------------------
    // 0. Mode Dispatcher & Shared Configuration Registers
    // -------------------------------------------------------------------------
    localparam [1:0] MODE_IDLE = 2'd0,
                     MODE_RAW  = 2'd1,
                     MODE_WG4  = 2'd2;

    reg [1:0]  mode_state;
    reg [15:0] cfg_out_beats;
    reg        soft_clear_pulse;
    reg        wg4_reset_pm_pulse;
    reg        wg4_trig_absent_mute;

    // WG4 M-Plane, DLM, & S-Plane Registers
    reg [8:0]   cfg_carrier_prbs;
    reg [3:0]   cfg_mplane_epoch;
    reg         cfg_tx_array_en;
    reg         cfg_tdd_dl_slot_en;
    reg         cfg_bypass_dpd;
    reg [11:0]  cfg_fft_scale_sch;
    reg         cfg_require_splane_lock;
    reg         cfg_ul_iq_whiten_en;
    reg [15:0]  cfg_active_eaxc;
    reg signed [11:0] cfg_freq_offset_sc;

    reg [15:0]  cfg_t2a_min_cp_dl_us, cfg_t2a_max_cp_dl_us;
    reg [15:0]  cfg_t2a_min_up_us,    cfg_t2a_max_up_us;
    reg [15:0]  cfg_t2a_min_cp_ul_us, cfg_t2a_max_cp_ul_us;
    reg [15:0]  cfg_arrival_lead_us;
    reg [6:0]   cfg_absent_slot_sym;

    reg signed [31:0] cfg_phc_trim_s32;
    reg [31:0]  cfg_ptp_holdover_cycles;
    reg [23:0]  cfg_ptp_sync_timeout_cycles;
    reg [7:0]   cfg_ptp_domain;

    reg         ps_grant_poke_stb;
    reg [31:0]  ps_grant_poke_w0;
    reg [31:0]  ps_grant_poke_w1;

    // Output Elastic FIFO Signals
    reg [127:0] fifo_mem [0:63];
    reg [5:0]   fifo_wptr;
    reg [5:0]   fifo_rptr;
    reg [6:0]   fifo_count;
    wire        fifo_almost_full = (fifo_count >= 7'd48);

    // Raw Mode Signals
    reg [11:0]  beat_idx;
    reg [1:0]   unpack_rem;
    reg [3:0]   drain_cnt;

    wire wg4_idle;
    wire wg4_s_tready;

    wire [23:0] beat0_mac_oui = {s_axis_tdata[7:0], s_axis_tdata[15:8], s_axis_tdata[23:16]};
    wire [15:0] beat0_ethtype = {s_axis_tdata[103:96], s_axis_tdata[111:104]};
    wire        beat0_is_wg4  = (beat0_ethtype == 16'h8100) &&
                                ((beat0_mac_oui == 24'h000A35) || (beat0_mac_oui == 24'h011B19));

    wire raw_can_ready = aresetn && (!fifo_almost_full) && (unpack_rem == 2'd0) && (drain_cnt == 4'd0);
    wire wg4_active    = (mode_state == MODE_WG4) || ((mode_state == MODE_IDLE) && wg4_idle && s_axis_tvalid && beat0_is_wg4);
    wire raw_active    = (mode_state == MODE_RAW) || ((mode_state == MODE_IDLE) && wg4_idle && s_axis_tvalid && (!beat0_is_wg4));

    assign s_axis_tready = (mode_state == MODE_WG4) ? wg4_s_tready :
                           (mode_state == MODE_RAW) ? raw_can_ready :
                           (wg4_idle ? (beat0_is_wg4 ? wg4_s_tready : raw_can_ready) : 1'b0);

    wire s_fire     = s_axis_tvalid && s_axis_tready;
    wire raw_s_fire = raw_active && s_fire;
    wire m_fire     = m_axis_tvalid && m_axis_tready;

    always @(posedge aclk) begin
        if (!aresetn || soft_clear_pulse) begin
            mode_state <= MODE_IDLE;
        end else begin
            case (mode_state)
                MODE_IDLE: begin
                    if (wg4_idle && wg4_trig_absent_mute) begin
                        mode_state <= MODE_WG4;
                    end else if (s_fire) begin
                        mode_state <= beat0_is_wg4 ? MODE_WG4 : MODE_RAW;
                    end
                end
                MODE_RAW: begin
                    if (drain_cnt == 4'd1)
                        mode_state <= MODE_IDLE;
                end
                MODE_WG4: begin
                    if (wg4_idle && (!wg4_trig_absent_mute))
                        mode_state <= MODE_IDLE;
                end
                default: mode_state <= MODE_IDLE;
            endcase
        end
    end

    // -------------------------------------------------------------------------
    // 1. Legacy 8-Beat C/M-Plane Header Loader & 4-Sample/Beat II=1 Unpacker
    // -------------------------------------------------------------------------
    reg signed [15:0] cfg_r [0:15];
    reg signed [15:0] w_re  [0:23];
    reg signed [15:0] w_im  [0:23];

    reg               dut_valid_in_r;
    reg signed [15:0] dut_xr_r, dut_xi_r;
    reg signed [15:0] pend_xr1, pend_xi1, pend_xr2, pend_xi2, pend_xr3, pend_xi3;
    reg               pend_last_beat;
    integer           ii;

    wire [3:0] tap_grp = beat_idx[3:0] - 4'd2;

    always @(posedge aclk) begin
        if (!aresetn || soft_clear_pulse) begin
            beat_idx       <= 12'd0;
            unpack_rem     <= 2'd0;
            drain_cnt      <= 4'd0;
            dut_valid_in_r <= 1'b0;
            dut_xr_r       <= 16'sd0;
            dut_xi_r       <= 16'sd0;
            pend_xr1 <= 16'sd0; pend_xi1 <= 16'sd0;
            pend_xr2 <= 16'sd0; pend_xi2 <= 16'sd0;
            pend_xr3 <= 16'sd0; pend_xi3 <= 16'sd0;
            pend_last_beat <= 1'b0;
            for (ii = 0; ii < 16; ii = ii + 1) cfg_r[ii] <= 16'sd0;
            cfg_r[3] <= 16'sd8192;
            cfg_r[5] <= 16'sd8192;
            cfg_r[6] <= 16'sd8192;
            cfg_r[9] <= 16'sd12288;
            for (ii = 0; ii < 24; ii = ii + 1) begin
                w_re[ii] <= (ii == 0) ? 16'sd8192 : 16'sd0;
                w_im[ii] <= 16'sd0;
            end
        end else begin
            dut_valid_in_r <= 1'b0;
            if (drain_cnt != 4'd0) begin
                drain_cnt <= drain_cnt - 4'd1;
                dut_xr_r  <= 16'sd0;
                dut_xi_r  <= 16'sd0;
            end else if (unpack_rem == 2'd3) begin
                dut_valid_in_r <= 1'b1;
                dut_xr_r       <= pend_xr1;
                dut_xi_r       <= pend_xi1;
                unpack_rem     <= 2'd2;
            end else if (unpack_rem == 2'd2) begin
                dut_valid_in_r <= 1'b1;
                dut_xr_r       <= pend_xr2;
                dut_xi_r       <= pend_xi2;
                unpack_rem     <= 2'd1;
            end else if (unpack_rem == 2'd1) begin
                dut_valid_in_r <= 1'b1;
                dut_xr_r       <= pend_xr3;
                dut_xi_r       <= pend_xi3;
                unpack_rem     <= 2'd0;
                if (pend_last_beat) begin
                    beat_idx  <= 12'd0;
                    drain_cnt <= 4'd15;
                end else begin
                    beat_idx <= beat_idx + 12'd1;
                end
            end else if (raw_s_fire) begin
                if (beat_idx == 12'd0) begin
                    cfg_r[0] <= $signed(s_axis_tdata[ 15:  0]);
                    cfg_r[1] <= $signed(s_axis_tdata[ 31: 16]);
                    cfg_r[2] <= $signed(s_axis_tdata[ 47: 32]);
                    cfg_r[3] <= $signed(s_axis_tdata[ 63: 48]);
                    cfg_r[4] <= $signed(s_axis_tdata[ 79: 64]);
                    cfg_r[5] <= $signed(s_axis_tdata[ 95: 80]);
                    cfg_r[6] <= $signed(s_axis_tdata[111: 96]);
                    cfg_r[7] <= $signed(s_axis_tdata[127:112]);
                    beat_idx <= 12'd1;
                end else if (beat_idx == 12'd1) begin
                    cfg_r[ 8] <= $signed(s_axis_tdata[ 15:  0]);
                    cfg_r[ 9] <= $signed(s_axis_tdata[ 31: 16]);
                    cfg_r[10] <= $signed(s_axis_tdata[ 47: 32]);
                    cfg_r[11] <= $signed(s_axis_tdata[ 63: 48]);
                    cfg_r[12] <= $signed(s_axis_tdata[ 79: 64]);
                    cfg_r[13] <= $signed(s_axis_tdata[ 95: 80]);
                    cfg_r[14] <= $signed(s_axis_tdata[111: 96]);
                    cfg_r[15] <= $signed(s_axis_tdata[127:112]);
                    beat_idx  <= 12'd2;
                end else if (beat_idx < 12'd8) begin
                    w_re[{tap_grp[2:0], 2'd0}] <= $signed(s_axis_tdata[ 15:  0]);
                    w_im[{tap_grp[2:0], 2'd0}] <= $signed(s_axis_tdata[ 31: 16]);
                    w_re[{tap_grp[2:0], 2'd1}] <= $signed(s_axis_tdata[ 47: 32]);
                    w_im[{tap_grp[2:0], 2'd1}] <= $signed(s_axis_tdata[ 63: 48]);
                    w_re[{tap_grp[2:0], 2'd2}] <= $signed(s_axis_tdata[ 79: 64]);
                    w_im[{tap_grp[2:0], 2'd2}] <= $signed(s_axis_tdata[ 95: 80]);
                    w_re[{tap_grp[2:0], 2'd3}] <= $signed(s_axis_tdata[111: 96]);
                    w_im[{tap_grp[2:0], 2'd3}] <= $signed(s_axis_tdata[127:112]);
                    beat_idx <= beat_idx + 12'd1;
                end else begin
                    dut_valid_in_r <= 1'b1;
                    dut_xr_r       <= $signed(s_axis_tdata[ 15:  0]);
                    dut_xi_r       <= $signed(s_axis_tdata[ 31: 16]);
                    pend_xr1       <= $signed(s_axis_tdata[ 47: 32]);
                    pend_xi1       <= $signed(s_axis_tdata[ 63: 48]);
                    pend_xr2       <= $signed(s_axis_tdata[ 79: 64]);
                    pend_xi2       <= $signed(s_axis_tdata[ 95: 80]);
                    pend_xr3       <= $signed(s_axis_tdata[111: 96]);
                    pend_xi3       <= $signed(s_axis_tdata[127:112]);
                    pend_last_beat <= (s_axis_tlast || (beat_idx == 12'd1031));
                    unpack_rem     <= 2'd3;
                end
            end
        end
    end

    // -------------------------------------------------------------------------
    // 2. O-RAN WG4 4-Plane Subsystem (`oran_wg4_allplanes_subsys`)
    // -------------------------------------------------------------------------
    wire               wg4_use_dut, wg4_dut_dir_ul, wg4_dut_valid_in, wg4_dut_drain_active;
    wire signed [15:0] wg4_dut_xr, wg4_dut_xi;
    wire               wg4_sample_valid;
    wire signed [15:0] wg4_sample_re, wg4_sample_im;

    wire [31:0] pm_rx_total, pm_rx_on_time, pm_rx_early, pm_rx_late;
    wire [31:0] pm_cplane_grants, pm_tx_symbols, pm_muted_late_symbols;
    wire [15:0] pm_seq_gaps, pm_rx_dropped;
    wire [63:0] phc_ns;
    wire [1:0]  splane_state;
    wire [7:0]  ptp_clock_class;
    wire        splane_radio_time_valid;
    wire [15:0] ptp_rx_cnt;
    wire [31:0] ptp_last_rx_phc_ns_lo;
    wire signed [15:0] ext11_bfw_re_s16, ext11_bfw_im_s16;
    wire        ext11_bfw_valid;
    wire [31:0] last_cplane_info;
    wire [31:0] prach_subband_energy;
    wire [19:0] prach_peak_pwr;
    wire [11:0] prach_peak_bin;
    wire        tdd_tx_active_pin;

    wire               dut_step_en;
    wire               dut_ce_out;
    wire               dut_raw_valid_out;
    wire               dut_valid_out = dut_raw_valid_out && dut_step_en;
    wire signed [15:0] dut_y_re, dut_y_im;

    oran_wg4_allplanes_subsys u_wg4_allplanes (
        .aclk                        (aclk),
        .aresetn                     (aresetn),
        .soft_reset_pm               (wg4_reset_pm_pulse),
        .trig_absent_up_mute         (wg4_trig_absent_mute),

        .wg4_active                  (wg4_active),
        .s_axis_tdata                (s_axis_tdata),
        .s_axis_tvalid               (s_axis_tvalid),
        .s_axis_tready               (wg4_s_tready),
        .s_axis_tlast                (s_axis_tlast),
        .wg4_idle                    (wg4_idle),

        .m_axis_fft_cfg_tdata        (m_axis_fft_cfg_tdata),
        .m_axis_fft_cfg_tvalid       (m_axis_fft_cfg_tvalid),
        .m_axis_fft_cfg_tready       (m_axis_fft_cfg_tready),

        .m_axis_fft_in_tdata         (m_axis_fft_in_tdata),
        .m_axis_fft_in_tvalid        (m_axis_fft_in_tvalid),
        .m_axis_fft_in_tready        (m_axis_fft_in_tready),
        .m_axis_fft_in_tlast         (m_axis_fft_in_tlast),

        .s_axis_fft_out_tdata        (s_axis_fft_out_tdata),
        .s_axis_fft_out_tvalid       (s_axis_fft_out_tvalid),
        .s_axis_fft_out_tready       (s_axis_fft_out_tready),
        .s_axis_fft_out_tlast        (s_axis_fft_out_tlast),

        .wg4_use_dut                 (wg4_use_dut),
        .wg4_dut_dir_ul              (wg4_dut_dir_ul),
        .wg4_dut_valid_in            (wg4_dut_valid_in),
        .wg4_dut_drain_active        (wg4_dut_drain_active),
        .wg4_dut_xr                  (wg4_dut_xr),
        .wg4_dut_xi                  (wg4_dut_xi),
        .dut_valid_out               (dut_valid_out),
        .dut_y_re                    (dut_y_re),
        .dut_y_im                    (dut_y_im),

        .out_fifo_almost_full        (fifo_almost_full),
        .wg4_sample_valid            (wg4_sample_valid),
        .wg4_sample_re               (wg4_sample_re),
        .wg4_sample_im               (wg4_sample_im),

        .cfg_carrier_prbs            (cfg_carrier_prbs),
        .cfg_mplane_epoch            (cfg_mplane_epoch),
        .cfg_tx_array_en             (cfg_tx_array_en),
        .cfg_tdd_dl_slot_en          (cfg_tdd_dl_slot_en),
        .cfg_bypass_dpd              (cfg_bypass_dpd),
        .cfg_fft_scale_sch           (cfg_fft_scale_sch),
        .cfg_require_splane_lock     (cfg_require_splane_lock),
        .cfg_ul_iq_whiten_en         (cfg_ul_iq_whiten_en),
        .cfg_active_eaxc             (cfg_active_eaxc),
        .cfg_freq_offset_sc          (cfg_freq_offset_sc),
        .cfg_t2a_min_cp_dl_us        (cfg_t2a_min_cp_dl_us),
        .cfg_t2a_max_cp_dl_us        (cfg_t2a_max_cp_dl_us),
        .cfg_t2a_min_up_us           (cfg_t2a_min_up_us),
        .cfg_t2a_max_up_us           (cfg_t2a_max_up_us),
        .cfg_t2a_min_cp_ul_us        (cfg_t2a_min_cp_ul_us),
        .cfg_t2a_max_cp_ul_us        (cfg_t2a_max_cp_ul_us),
        .cfg_arrival_lead_us         (cfg_arrival_lead_us),
        .cfg_absent_slot_sym         (cfg_absent_slot_sym),
        .cfg_phc_trim_s32            (cfg_phc_trim_s32),
        .cfg_ptp_holdover_cycles     (cfg_ptp_holdover_cycles),
        .cfg_ptp_sync_timeout_cycles (cfg_ptp_sync_timeout_cycles),
        .cfg_ptp_domain              (cfg_ptp_domain),

        .ps_grant_poke_stb           (ps_grant_poke_stb),
        .ps_grant_poke_w0            (ps_grant_poke_w0),
        .ps_grant_poke_w1            (ps_grant_poke_w1),

        .pm_rx_total                 (pm_rx_total),
        .pm_rx_on_time               (pm_rx_on_time),
        .pm_rx_early                 (pm_rx_early),
        .pm_rx_late                  (pm_rx_late),
        .pm_cplane_grants            (pm_cplane_grants),
        .pm_tx_symbols               (pm_tx_symbols),
        .pm_muted_late_symbols       (pm_muted_late_symbols),
        .pm_seq_gaps                 (pm_seq_gaps),
        .pm_rx_dropped               (pm_rx_dropped),

        .phc_ns                      (phc_ns),
        .splane_state                (splane_state),
        .ptp_clock_class             (ptp_clock_class),
        .splane_radio_time_valid     (splane_radio_time_valid),
        .ptp_rx_cnt                  (ptp_rx_cnt),
        .ptp_last_rx_phc_ns_lo       (ptp_last_rx_phc_ns_lo),

        .ext11_bfw_re_s16            (ext11_bfw_re_s16),
        .ext11_bfw_im_s16            (ext11_bfw_im_s16),
        .ext11_bfw_valid             (ext11_bfw_valid),
        .last_cplane_info            (last_cplane_info),

        .prach_subband_energy        (prach_subband_energy),
        .prach_peak_pwr              (prach_peak_pwr),
        .prach_peak_bin              (prach_peak_bin),
        .tdd_tx_active_pin           (tdd_tx_active_pin)
    );

    // -------------------------------------------------------------------------
    // 3. Simulink HDL Coder Generated 14-Stage Bidirectional Split-7.2x O-RU Core
    // -------------------------------------------------------------------------
    wire               mux_dut_valid_in = wg4_use_dut ? wg4_dut_valid_in : dut_valid_in_r;
    assign             dut_step_en      = wg4_use_dut ? (wg4_dut_valid_in || wg4_dut_drain_active)
                                                      : (dut_valid_in_r || (drain_cnt != 4'd0));
    wire signed [15:0] mux_dut_xr       = wg4_use_dut ? wg4_dut_xr : dut_xr_r;
    wire signed [15:0] mux_dut_xi       = wg4_use_dut ? wg4_dut_xi : dut_xi_r;
    wire signed [15:0] mux_cfg0         = wg4_use_dut ? (wg4_dut_dir_ul ? 16'sd1 : 16'sd0) : cfg_r[0];
    wire signed [15:0] mux_cfg1         = wg4_use_dut ? 16'sd0    : cfg_r[1];
    wire signed [15:0] mux_cfg2         = wg4_use_dut ? 16'sd0    : cfg_r[2];
    wire signed [15:0] mux_cfg3         = wg4_use_dut ? 16'sd8192 : cfg_r[3];
    wire signed [15:0] mux_cfg4         = wg4_use_dut ? 16'sd0    : cfg_r[4];

    AI_ORU_7P2X_DUT u_ai_oru_7p2x_core (
        .clk             (aclk),
        .reset           ((!aresetn) || soft_clear_pulse),
        .clk_enable      (dut_step_en),
        .valid_in        (mux_dut_valid_in),
        .x_in_re_s16     (mux_dut_xr),
        .x_in_im_s16     (mux_dut_xi),
        .cfg_oru_s16_0   (mux_cfg0), .cfg_oru_s16_1   (mux_cfg1), .cfg_oru_s16_2   (mux_cfg2), .cfg_oru_s16_3   (mux_cfg3),
        .cfg_oru_s16_4   (mux_cfg4), .cfg_oru_s16_5   (cfg_r[ 5]), .cfg_oru_s16_6   (cfg_r[ 6]), .cfg_oru_s16_7   (cfg_r[ 7]),
        .cfg_oru_s16_8   (cfg_r[ 8]), .cfg_oru_s16_9   (cfg_r[ 9]), .cfg_oru_s16_10  (cfg_r[10]), .cfg_oru_s16_11  (cfg_r[11]),
        .w_dvr_re_s16_0  (w_re[ 0]), .w_dvr_re_s16_1  (w_re[ 1]), .w_dvr_re_s16_2  (w_re[ 2]), .w_dvr_re_s16_3  (w_re[ 3]),
        .w_dvr_re_s16_4  (w_re[ 4]), .w_dvr_re_s16_5  (w_re[ 5]), .w_dvr_re_s16_6  (w_re[ 6]), .w_dvr_re_s16_7  (w_re[ 7]),
        .w_dvr_re_s16_8  (w_re[ 8]), .w_dvr_re_s16_9  (w_re[ 9]), .w_dvr_re_s16_10 (w_re[10]), .w_dvr_re_s16_11 (w_re[11]),
        .w_dvr_re_s16_12 (w_re[12]), .w_dvr_re_s16_13 (w_re[13]), .w_dvr_re_s16_14 (w_re[14]), .w_dvr_re_s16_15 (w_re[15]),
        .w_dvr_re_s16_16 (w_re[16]), .w_dvr_re_s16_17 (w_re[17]), .w_dvr_re_s16_18 (w_re[18]), .w_dvr_re_s16_19 (w_re[19]),
        .w_dvr_re_s16_20 (w_re[20]), .w_dvr_re_s16_21 (w_re[21]), .w_dvr_re_s16_22 (w_re[22]), .w_dvr_re_s16_23 (w_re[23]),
        .w_dvr_im_s16_0  (w_im[ 0]), .w_dvr_im_s16_1  (w_im[ 1]), .w_dvr_im_s16_2  (w_im[ 2]), .w_dvr_im_s16_3  (w_im[ 3]),
        .w_dvr_im_s16_4  (w_im[ 4]), .w_dvr_im_s16_5  (w_im[ 5]), .w_dvr_im_s16_6  (w_im[ 6]), .w_dvr_im_s16_7  (w_im[ 7]),
        .w_dvr_im_s16_8  (w_im[ 8]), .w_dvr_im_s16_9  (w_im[ 9]), .w_dvr_im_s16_10 (w_im[10]), .w_dvr_im_s16_11 (w_im[11]),
        .w_dvr_im_s16_12 (w_im[12]), .w_dvr_im_s16_13 (w_im[13]), .w_dvr_im_s16_14 (w_im[14]), .w_dvr_im_s16_15 (w_im[15]),
        .w_dvr_im_s16_16 (w_im[16]), .w_dvr_im_s16_17 (w_im[17]), .w_dvr_im_s16_18 (w_im[18]), .w_dvr_im_s16_19 (w_im[19]),
        .w_dvr_im_s16_20 (w_im[20]), .w_dvr_im_s16_21 (w_im[21]), .w_dvr_im_s16_22 (w_im[22]), .w_dvr_im_s16_23 (w_im[23]),
        .ce_out          (dut_ce_out),
        .valid_out       (dut_raw_valid_out),
        .y_oru_re_s16    (dut_y_re),
        .y_oru_im_s16    (dut_y_im)
    );

    // -------------------------------------------------------------------------
    // 4. Shared 4-Sample -> 128-Bit Output Packer & 64-Deep Elastic Output FIFO
    // -------------------------------------------------------------------------
    wire               out_sample_valid = (mode_state == MODE_RAW) ? dut_valid_out : wg4_sample_valid;
    wire signed [15:0] out_sample_re    = (mode_state == MODE_RAW) ? dut_y_re      : wg4_sample_re;
    wire signed [15:0] out_sample_im    = (mode_state == MODE_RAW) ? dut_y_im      : wg4_sample_im;

    reg [1:0]   pack_idx;
    reg [95:0]  pack_stg;
    reg         pack_push;
    reg [127:0] pack_word128;

    always @(posedge aclk) begin
        if (!aresetn || soft_clear_pulse) begin
            pack_idx     <= 2'd0;
            pack_stg     <= 96'd0;
            pack_push    <= 1'b0;
            pack_word128 <= 128'd0;
        end else begin
            pack_push <= 1'b0;
            if (out_sample_valid) begin
                case (pack_idx)
                    2'd0: begin pack_stg[31:0]  <= {out_sample_im, out_sample_re}; pack_idx <= 2'd1; end
                    2'd1: begin pack_stg[63:32] <= {out_sample_im, out_sample_re}; pack_idx <= 2'd2; end
                    2'd2: begin pack_stg[95:64] <= {out_sample_im, out_sample_re}; pack_idx <= 2'd3; end
                    2'd3: begin
                        pack_word128 <= {out_sample_im, out_sample_re, pack_stg};
                        pack_push    <= 1'b1;
                        pack_idx     <= 2'd0;
                    end
                endcase
            end
        end
    end

    reg [15:0] pkt_out_cnt;
    assign m_axis_tvalid = (fifo_count != 7'd0);
    assign m_axis_tdata  = fifo_mem[fifo_rptr];
    assign m_axis_tlast  = m_axis_tvalid && (pkt_out_cnt == (cfg_out_beats - 16'd1));

    wire fifo_push = pack_push && (fifo_count < 7'd64);
    wire fifo_pop  = m_fire;

    always @(posedge aclk) begin
        if (!aresetn || soft_clear_pulse) begin
            fifo_wptr   <= 6'd0;
            fifo_rptr   <= 6'd0;
            fifo_count  <= 7'd0;
            pkt_out_cnt <= 16'd0;
        end else begin
            if (fifo_push) begin
                fifo_mem[fifo_wptr] <= pack_word128;
                fifo_wptr <= fifo_wptr + 6'd1;
            end
            if (fifo_pop) begin
                fifo_rptr <= fifo_rptr + 6'd1;
                if (pkt_out_cnt == (cfg_out_beats - 16'd1))
                    pkt_out_cnt <= 16'd0;
                else
                    pkt_out_cnt <= pkt_out_cnt + 16'd1;
            end
            case ({fifo_push, fifo_pop})
                2'b10: fifo_count <= fifo_count + 7'd1;
                2'b01: fifo_count <= fifo_count - 7'd1;
                default: fifo_count <= fifo_count;
            endcase
        end
    end

    // -------------------------------------------------------------------------
    // 5. 32-Bit/Sample IEEE 802.3 Streaming CRC-32 & Cycle Telemetry
    // -------------------------------------------------------------------------
    function [31:0] next_crc32_32b;
        input [31:0] crc_in;
        input [31:0] data_32;
        reg   [31:0] c;
        reg   [7:0]  b_val;
        integer      bi, ki;
        begin
            c = crc_in;
            for (bi = 0; bi < 4; bi = bi + 1) begin
                b_val = data_32[bi*8 +: 8];
                c = c ^ {24'd0, b_val};
                for (ki = 0; ki < 8; ki = ki + 1)
                    c = c[0] ? ((c >> 1) ^ 32'hEDB88320) : (c >> 1);
            end
            next_crc32_32b = c;
        end
    endfunction

    reg [31:0] in_beats_cnt, out_beats_cnt, active_cycles_cnt, crc32_state;
    reg        timer_run, done_sticky;
    reg        crc_v_r;
    reg [31:0] crc_d_r;

    always @(posedge aclk) begin
        if (!aresetn || soft_clear_pulse) begin
            in_beats_cnt      <= 32'd0;
            out_beats_cnt     <= 32'd0;
            active_cycles_cnt <= 32'd0;
            timer_run         <= 1'b0;
            done_sticky       <= 1'b0;
            crc_v_r           <= 1'b0;
            crc_d_r           <= 32'd0;
            crc32_state       <= 32'hFFFF_FFFF;
        end else begin
            crc_v_r <= out_sample_valid;
            crc_d_r <= {out_sample_im, out_sample_re};
            if (crc_v_r) begin
                crc32_state <= next_crc32_32b(crc32_state, crc_d_r);
            end
            if (s_fire) begin
                in_beats_cnt <= in_beats_cnt + 32'd1;
                if (!timer_run && !done_sticky) begin
                    timer_run         <= 1'b1;
                    active_cycles_cnt <= 32'd1;
                end
            end
            if (timer_run) begin
                if (m_fire && m_axis_tlast) begin
                    timer_run   <= 1'b0;
                    done_sticky <= 1'b1;
                end else if (!(s_fire && (in_beats_cnt == 32'd0))) begin
                    active_cycles_cnt <= active_cycles_cnt + 32'd1;
                end
            end
            if (m_fire) begin
                out_beats_cnt <= out_beats_cnt + 32'd1;
            end
        end
    end

    wire [31:0] stream_crc32_final = ~crc32_state;

    // -------------------------------------------------------------------------
    // 6. AXI4-Lite Slave O-RAN WG4 4-Plane Register Bank (@ 0x8000_0000)
    // -------------------------------------------------------------------------
    reg [C_S_AXI_ADDR_WIDTH-1:0] awaddr_lat;
    reg                          aw_got, w_got;
    reg [C_S_AXI_DATA_WIDTH-1:0] wdata_lat;

    always @(posedge aclk) begin
        if (!aresetn) begin
            S_AXI_AWREADY <= 1'b0; S_AXI_WREADY <= 1'b0; S_AXI_BVALID <= 1'b0;
            S_AXI_ARREADY <= 1'b0; S_AXI_RVALID <= 1'b0; S_AXI_RDATA  <= 32'd0;
            aw_got <= 1'b0; w_got <= 1'b0; awaddr_lat <= 8'd0; wdata_lat <= 32'd0;

            soft_clear_pulse            <= 1'b0;
            wg4_reset_pm_pulse          <= 1'b0;
            wg4_trig_absent_mute        <= 1'b0;
            ps_grant_poke_stb           <= 1'b0;
            ps_grant_poke_w0            <= 32'd0;
            ps_grant_poke_w1            <= 32'd0;
            cfg_out_beats               <= 16'd1024;

            cfg_carrier_prbs            <= 9'd273;
            cfg_mplane_epoch            <= 4'd0;
            cfg_tx_array_en             <= 1'b1;
            cfg_tdd_dl_slot_en          <= 1'b1;
            cfg_bypass_dpd              <= 1'b1;
            cfg_fft_scale_sch           <= 12'h555; // Unitary 1/64 scaling across 6 radix-4 stages
            cfg_require_splane_lock     <= 1'b0;
            cfg_ul_iq_whiten_en         <= 1'b0;
            cfg_active_eaxc             <= 16'h0001;
            cfg_freq_offset_sc          <= 12'sd0;

            cfg_t2a_min_cp_dl_us        <= 16'd200;
            cfg_t2a_max_cp_dl_us        <= 16'd556;
            cfg_t2a_min_up_us           <= 16'd70;
            cfg_t2a_max_up_us           <= 16'd390;
            cfg_t2a_min_cp_ul_us        <= 16'd180;
            cfg_t2a_max_cp_ul_us        <= 16'd522;
            cfg_arrival_lead_us         <= 16'd250;
            cfg_absent_slot_sym         <= 7'd0;

            cfg_phc_trim_s32            <= 32'sd0;
            cfg_ptp_holdover_cycles     <= 32'd450_000_000;
            cfg_ptp_sync_timeout_cycles <= 24'hFF_FFFF;
            cfg_ptp_domain              <= 8'd24;
        end else begin
            soft_clear_pulse     <= 1'b0;
            wg4_reset_pm_pulse   <= 1'b0;
            wg4_trig_absent_mute <= 1'b0;
            ps_grant_poke_stb    <= 1'b0;
            S_AXI_AWREADY        <= 1'b0;
            S_AXI_WREADY         <= 1'b0;

            if (S_AXI_AWVALID && !aw_got && !S_AXI_BVALID) begin
                S_AXI_AWREADY <= 1'b1; awaddr_lat <= S_AXI_AWADDR; aw_got <= 1'b1;
            end
            if (S_AXI_WVALID && !w_got && !S_AXI_BVALID) begin
                S_AXI_WREADY <= 1'b1; wdata_lat <= S_AXI_WDATA; w_got <= 1'b1;
            end
            if (aw_got && w_got && !S_AXI_BVALID) begin
                case (awaddr_lat[7:2])
                    6'h00: begin
                        soft_clear_pulse     <= wdata_lat[0];
                        wg4_reset_pm_pulse   <= wdata_lat[1];
                        wg4_trig_absent_mute <= wdata_lat[2];
                    end
                    6'h02: cfg_out_beats <= wdata_lat[15:0];
                    6'h09: begin
                        cfg_carrier_prbs        <= wdata_lat[8:0];
                        cfg_mplane_epoch        <= wdata_lat[12:9];
                        cfg_tx_array_en         <= wdata_lat[13];
                        cfg_tdd_dl_slot_en      <= wdata_lat[14];
                        cfg_bypass_dpd          <= wdata_lat[15];
                        cfg_fft_scale_sch       <= wdata_lat[27:16];
                        cfg_require_splane_lock <= wdata_lat[28];
                        cfg_ul_iq_whiten_en     <= wdata_lat[29];
                    end
                    6'h0A: begin
                        cfg_active_eaxc    <= wdata_lat[15:0];
                        cfg_freq_offset_sc <= $signed(wdata_lat[27:16]);
                    end
                    6'h0B: begin
                        cfg_t2a_min_cp_dl_us <= wdata_lat[15:0];
                        cfg_t2a_max_cp_dl_us <= wdata_lat[31:16];
                    end
                    6'h0C: begin
                        cfg_t2a_min_up_us <= wdata_lat[15:0];
                        cfg_t2a_max_up_us <= wdata_lat[31:16];
                    end
                    6'h0D: begin
                        cfg_t2a_min_cp_ul_us <= wdata_lat[15:0];
                        cfg_t2a_max_cp_ul_us <= wdata_lat[31:16];
                    end
                    6'h0E: begin
                        cfg_arrival_lead_us <= wdata_lat[15:0];
                        cfg_absent_slot_sym <= wdata_lat[22:16];
                    end
                    6'h0F: cfg_phc_trim_s32        <= $signed(wdata_lat);
                    6'h10: cfg_ptp_holdover_cycles <= wdata_lat;
                    6'h11: begin
                        cfg_ptp_sync_timeout_cycles <= wdata_lat[23:0];
                        cfg_ptp_domain              <= wdata_lat[31:24];
                    end
                    6'h22: begin
                        ps_grant_poke_w0  <= wdata_lat;
                        ps_grant_poke_stb <= 1'b1;
                    end
                    6'h23: ps_grant_poke_w1 <= wdata_lat;
                    default: ;
                endcase
                aw_got <= 1'b0; w_got <= 1'b0; S_AXI_BVALID <= 1'b1;
            end else if (S_AXI_BVALID && S_AXI_BREADY) begin
                S_AXI_BVALID <= 1'b0;
            end

            S_AXI_ARREADY <= 1'b0;
            if (S_AXI_ARVALID && !S_AXI_RVALID && !S_AXI_ARREADY) begin
                S_AXI_ARREADY <= 1'b1;
                S_AXI_RVALID  <= 1'b1;
                case (S_AXI_ARADDR[7:2])
                    6'h00: S_AXI_RDATA <= 32'd0;
                    6'h01: S_AXI_RDATA <= {12'd0, wg4_idle, tdd_tx_active_pin, splane_state, 1'b0,
                                           fifo_count, 3'd0, cfg_r[1][0], cfg_r[0][0], done_sticky, s_axis_tready, timer_run};
                    6'h02: S_AXI_RDATA <= {16'd0, cfg_out_beats};
                    6'h03: S_AXI_RDATA <= active_cycles_cnt;
                    6'h04: S_AXI_RDATA <= 32'h0607_7202; // v2.0: 4-Plane WG4 + 4096-FFT + Split-7.2x AI-ORU
                    6'h05: S_AXI_RDATA <= in_beats_cnt;
                    6'h06: S_AXI_RDATA <= out_beats_cnt;
                    6'h07: S_AXI_RDATA <= stream_crc32_final;
                    6'h08: S_AXI_RDATA <= {cfg_r[14][15:0], cfg_r[15][15:0]};
                    6'h09: S_AXI_RDATA <= {2'd0, cfg_ul_iq_whiten_en, cfg_require_splane_lock, cfg_fft_scale_sch,
                                           cfg_bypass_dpd, cfg_tdd_dl_slot_en, cfg_tx_array_en, cfg_mplane_epoch, cfg_carrier_prbs};
                    6'h0A: S_AXI_RDATA <= {4'd0, cfg_freq_offset_sc, cfg_active_eaxc};
                    6'h0B: S_AXI_RDATA <= {cfg_t2a_max_cp_dl_us, cfg_t2a_min_cp_dl_us};
                    6'h0C: S_AXI_RDATA <= {cfg_t2a_max_up_us, cfg_t2a_min_up_us};
                    6'h0D: S_AXI_RDATA <= {cfg_t2a_max_cp_ul_us, cfg_t2a_min_cp_ul_us};
                    6'h0E: S_AXI_RDATA <= {9'd0, cfg_absent_slot_sym, cfg_arrival_lead_us};
                    6'h0F: S_AXI_RDATA <= cfg_phc_trim_s32;
                    6'h10: S_AXI_RDATA <= cfg_ptp_holdover_cycles;
                    6'h11: S_AXI_RDATA <= {cfg_ptp_domain, cfg_ptp_sync_timeout_cycles};
                    6'h12: S_AXI_RDATA <= pm_rx_total;
                    6'h13: S_AXI_RDATA <= pm_rx_on_time;
                    6'h14: S_AXI_RDATA <= pm_rx_early;
                    6'h15: S_AXI_RDATA <= pm_rx_late;
                    6'h16: S_AXI_RDATA <= pm_cplane_grants;
                    6'h17: S_AXI_RDATA <= pm_tx_symbols;
                    6'h18: S_AXI_RDATA <= pm_muted_late_symbols;
                    6'h19: S_AXI_RDATA <= {pm_rx_dropped, pm_seq_gaps};
                    6'h1A: S_AXI_RDATA <= phc_ns[31:0];
                    6'h1B: S_AXI_RDATA <= phc_ns[63:32];
                    6'h1C: S_AXI_RDATA <= {ptp_rx_cnt, ptp_clock_class, 5'd0, splane_radio_time_valid, splane_state};
                    6'h1D: S_AXI_RDATA <= ptp_last_rx_phc_ns_lo;
                    6'h1E: S_AXI_RDATA <= {ext11_bfw_im_s16, ext11_bfw_re_s16};
                    6'h1F: S_AXI_RDATA <= last_cplane_info;
                    6'h20: S_AXI_RDATA <= prach_subband_energy;
                    6'h21: S_AXI_RDATA <= {prach_peak_bin, prach_peak_pwr};
                    6'h22: S_AXI_RDATA <= ps_grant_poke_w0;
                    6'h23: S_AXI_RDATA <= ps_grant_poke_w1;
                    default: S_AXI_RDATA <= 32'hDEAD_BEEF;
                endcase
            end else if (S_AXI_RVALID && S_AXI_RREADY) begin
                S_AXI_RVALID <= 1'b0;
            end
        end
    end

    reg [23:0] hb_cnt;
    always @(posedge aclk) begin
        if (!aresetn) hb_cnt <= 24'd0;
        else          hb_cnt <= hb_cnt + 24'd1;
    end
    assign pl_led = {hb_cnt[23], splane_radio_time_valid, tdd_tx_active_pin, done_sticky};

endmodule
