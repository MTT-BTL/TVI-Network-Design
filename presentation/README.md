# Bộ trình bày TVI

- `output/TVI_Design_Present.pptx`: 12 slide có sơ đồ native chỉnh sửa được, không chứa block CLI. Speaker Notes chứa lời dẫn và nguồn.
- `KICH_BAN_15_20_PHUT.md`: lời dẫn khoảng 17 phút, mốc thời gian từng slide, thao tác demo, FAQ và phần giải thích code.
- `demo-cases.txt`: tóm tắt 9 bài, IP và kết quả mong đợi.
- `../demo_tvi_manual.py`: script chuẩn bị node cho người thuyết trình tự mở Telnet và ping.

## Dùng ngay mà không cần VPN

Mở PowerPoint và bật Presenter View để xem Notes. Slide 11 có hai phương án lời dẫn: offline hoặc live. Khi offline, nói rõ đó là sơ đồ minh họa cùng kết quả thu từ lần kiểm thử trước. Không trình bày như một lần ping trực tiếp đang chạy.

Để xem danh sách hoặc một thẻ hướng dẫn trên máy, các lệnh sau không kết nối GNS3:

```bash
python demo_tvi_manual.py --list
python demo_tvi_manual.py --preview guest-failover
```

## Khi bạn quyết định demo trực tiếp

Từ thư mục repository, bắt đầu với lab đã STOP rồi chạy:

```bash
python demo_tvi_manual.py
```

Script mặc định dùng host `10.8.0.1`, port `3080`, project `29e8ca61-13ca-4f96-80c2-d24665aadadb`, user `admin`. Mật khẩu lấy từ `GNS3_PASSWORD` hoặc prompt ẩn. Có thể đổi bằng các flag tương ứng.

Default có 6 bài chung một cụm 4 QEMU khoảng 4096 MiB theo template hiện tại. Boot trước giờ trình bày. Khi thấy READY, mở Telnet bằng địa chỉ và port thực tế mà script in. Giữ cửa sổ script để bấm Enter hoặc nhập số/key.

| Phím | Tác dụng |
|---|---|
| Enter | Chuyển bài kế |
| Số hoặc key | Chọn bài |
| r | In lại hướng dẫn, không giành console đang mở |
| u | In lệnh khôi phục |
| m | Hiện menu |
| q hoặc Ctrl+C | Dừng node do phiên bật, khôi phục auto-close |

Muốn có cả 9 bài:

```bash
python demo_tvi_manual.py --profile all
```

Bài 7–9 cần đổi cụm DC/WAN/QoS và chờ boot, nên dành cho câu hỏi thêm. Trong phần live khoảng 3–4 phút, ưu tiên bài **4, 5 rồi 6**. Không cố chạy toàn bộ 9 bài trong 15 phút.

## Điều cần nhớ

Script chỉ start/stop, chờ boot và in hướng dẫn. Nó không tự ping, không tự shutdown, không nạp config, không tự gắn nhãn PASS cho mạng.

Bạn tự khôi phục `no shutdown` trước khi chuyển bài sau tình huống lỗi. Không `write memory` khi đang giả lập lỗi. Node đã chạy ngoài phiên sẽ bị từ chối để tránh làm sai đường thử; script không tự tắt chúng.

Console READY chỉ xác nhận IOS đã lên. Với WAN, đọc route/BGP rồi thử ping tối đa 2–3 lượt sau hội tụ. BLOCK chỉ có ý nghĩa khi các ping đối chứng vẫn REPLY.

Bản script cuối chỉ được kiểm tra tĩnh theo yêu cầu không sử dụng thêm VPN. Lượt thử ban đầu kết thúc ở bước xác thực do không kết nối được API, trước khi bật node. Các kết quả mạng đã có nằm trong `../verification/ipv6-qos/verification-summary.json`.
