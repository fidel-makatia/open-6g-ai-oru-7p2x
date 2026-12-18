`timescale 1ns / 1ps
// =============================================================================
// Module : oru_7p2x_axis_dma_top
// Project: Option A (`open-6g-ai-oru-7p2x`) — Open-Source AI-Native O-RAN
//          Split-7.2x Bidirectional (DL + UL) 6G FR3 Digital O-RU Core
// Target : Real Digital AUP-ZU3 (AMD Zynq UltraScale+ XCZU3EG-2SFVC784E)
//
// 1,032-Beat Frame Format on `s_axis` (128 bits = 8 x int16/beat):
//   - Beats 0..7     (8 beats)   : O-RAN Split-7.2x C-Plane & M-Plane Runtime
//                                  Header (dir_mode, fh_mode, udCompParam exp,
//                                  BeamID phasor, UL I/Q whitener, Soft-CFR, &
//                                  24 complex Widely-Linear DVR-DPD / EQ taps).
//   - Beats 8..1031  (1,024 beats): 4,096 complex Q2.13 baseband samples
//                                  unpacked 1 complex sample/clock (`II = 1`).
//   - Output `m_axis`(1,024 beats): 4,096 processed DL DAC or UL Split-7.2x
//                                  Fronthaul complex samples (`8,192` int16)
//                                  with hardware IEEE 802.3 streaming CRC-32.
// =============================================================================

module oru_7p2x_axis_dma_top #(
    parameter integer C_S_AXI_ADDR_WIDTH = 8,
    parameter integer C_S_AXI_DATA_WIDTH = 32
)(
    input  wire                          aclk,
    input  wire                          aresetn,

    input  wire [127:0]                  s_axis_tdata,
    input  wire [15:0]                   s_axis_tkeep,
    input  wire                          s_axis_tvalid,
    output wire                          s_axis_tready,
    input  wire                          s_axis_tlast,

    output wire [127:0]                  m_axis_tdata,
    output wire [15:0]                   m_axis_tkeep,
    output wire                          m_axis_tvalid,
    input  wire                          m_axis_tready,
    output wire                          m_axis_tlast,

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

    reg [15:0] cfg_out_beats;
    reg        soft_clear_pulse;

    reg [127:0] fifo_mem [0:63];
    reg [5:0]   fifo_wptr;
    reg [5:0]   fifo_rptr;
    reg [6:0]   fifo_count;

    reg [11:0]  beat_idx;
    reg [1:0]   unpack_rem;
    reg [3:0]   drain_cnt;

    wire fifo_almost_full = (fifo_count >= 7'd48);
    assign s_axis_tready  = aresetn && (!fifo_almost_full) && (unpack_rem == 2'd0) && (drain_cnt == 4'd0);

    wire s_fire = s_axis_tvalid && s_axis_tready;
    wire m_fire = m_axis_tvalid && m_axis_tready;

    // -------------------------------------------------------------------------
    // 1. 8-Beat O-RAN C/M-Plane Header Loader & 4-Sample/Beat II=1 Unpacker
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
            cfg_r[5] <= 16'sd8192;
            cfg_r[6] <= 16'sd8192;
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
            end else if (s_fire) begin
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
    // 2. Simulink HDL Coder Generated 11-Stage Bidirectional Split-7.2x O-RU Core
    // -------------------------------------------------------------------------
    wire               dut_step_en = dut_valid_in_r || (drain_cnt != 4'd0);
    wire               dut_ce_out;
    wire               dut_raw_valid_out;
    wire               dut_valid_out = dut_raw_valid_out && dut_step_en;
    wire signed [15:0] dut_y_re, dut_y_im;

    AI_ORU_7P2X_DUT u_ai_oru_7p2x_core (
        .clk             (aclk),
        .reset           ((!aresetn) || soft_clear_pulse),
        .clk_enable      (dut_step_en),
        .valid_in        (dut_valid_in_r),
        .x_in_re_s16     (dut_xr_r),
        .x_in_im_s16     (dut_xi_r),
        .cfg_oru_s16_0   (cfg_r[ 0]), .cfg_oru_s16_1   (cfg_r[ 1]), .cfg_oru_s16_2   (cfg_r[ 2]), .cfg_oru_s16_3   (cfg_r[ 3]),
        .cfg_oru_s16_4   (cfg_r[ 4]), .cfg_oru_s16_5   (cfg_r[ 5]), .cfg_oru_s16_6   (cfg_r[ 6]), .cfg_oru_s16_7   (cfg_r[ 7]),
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
    // 3. 4-Sample -> 128-Bit Output Packer & 64-Deep Elastic Output FIFO
    // -------------------------------------------------------------------------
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
            if (dut_valid_out) begin
                case (pack_idx)
                    2'd0: begin pack_stg[31:0]  <= {dut_y_im, dut_y_re}; pack_idx <= 2'd1; end
                    2'd1: begin pack_stg[63:32] <= {dut_y_im, dut_y_re}; pack_idx <= 2'd2; end
                    2'd2: begin pack_stg[95:64] <= {dut_y_im, dut_y_re}; pack_idx <= 2'd3; end
                    2'd3: begin
                        pack_word128 <= {dut_y_im, dut_y_re, pack_stg};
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
    // 4. 32-Bit/Sample IEEE 802.3 Streaming CRC-32 & Cycle Telemetry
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
            crc_v_r <= dut_valid_out;
            crc_d_r <= {dut_y_im, dut_y_re};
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
    // 5. AXI4-Lite Slave O-RAN M-Plane / Telemetry Register Map (@ 0x8000_0000)
    // -------------------------------------------------------------------------
    reg [C_S_AXI_ADDR_WIDTH-1:0] awaddr_lat;
    reg                          aw_got, w_got;
    reg [C_S_AXI_DATA_WIDTH-1:0] wdata_lat;

    always @(posedge aclk) begin
        if (!aresetn) begin
            S_AXI_AWREADY <= 1'b0; S_AXI_WREADY <= 1'b0; S_AXI_BVALID <= 1'b0;
            S_AXI_ARREADY <= 1'b0; S_AXI_RVALID <= 1'b0; S_AXI_RDATA  <= 32'd0;
            aw_got <= 1'b0; w_got <= 1'b0; awaddr_lat <= 8'd0; wdata_lat <= 32'd0;
            soft_clear_pulse <= 1'b0;
            cfg_out_beats    <= 16'd1024;
        end else begin
            soft_clear_pulse <= 1'b0;
            S_AXI_AWREADY    <= 1'b0;
            S_AXI_WREADY     <= 1'b0;

            if (S_AXI_AWVALID && !aw_got && !S_AXI_BVALID) begin
                S_AXI_AWREADY <= 1'b1; awaddr_lat <= S_AXI_AWADDR; aw_got <= 1'b1;
            end
            if (S_AXI_WVALID && !w_got && !S_AXI_BVALID) begin
                S_AXI_WREADY <= 1'b1; wdata_lat <= S_AXI_WDATA; w_got <= 1'b1;
            end
            if (aw_got && w_got && !S_AXI_BVALID) begin
                case (awaddr_lat[7:2])
                    6'h00: soft_clear_pulse <= wdata_lat[0];
                    6'h02: cfg_out_beats    <= wdata_lat[15:0];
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
                    6'h01: S_AXI_RDATA <= {17'd0, fifo_count, 3'd0, cfg_r[1][0], cfg_r[0][0], done_sticky, s_axis_tready, timer_run};
                    6'h02: S_AXI_RDATA <= {16'd0, cfg_out_beats};
                    6'h03: S_AXI_RDATA <= active_cycles_cnt;
                    6'h04: S_AXI_RDATA <= 32'h0607_7200; // Signature: Open6G O-RAN 7.2x AI-ORU
                    6'h05: S_AXI_RDATA <= in_beats_cnt;
                    6'h06: S_AXI_RDATA <= out_beats_cnt;
                    6'h07: S_AXI_RDATA <= stream_crc32_final;
                    6'h08: S_AXI_RDATA <= {cfg_r[14][15:0], cfg_r[15][15:0]}; // {beam_id, slot_id}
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
    assign pl_led = {hb_cnt[23], done_sticky, cfg_r[0][0], cfg_r[1][0]};

endmodule
