GIỌNG ĐỌC VIỆT STUDIO · GIAO DIỆN MỚI CHO WINDOWS 10/11 x64

Bắt đầu
1. Giải nén cả ZIP vào một thư mục riêng.
2. Cài Python 3.12 x64 nếu chưa có: https://www.python.org/downloads/windows/
   Giữ tùy chọn Python Launcher (py) và Tcl/Tk khi cài. Kiểm tra: py -3.12 --version
3. Mở Mo_Tool.bat. Lần đầu cần Internet để tải VieNeu-TTS, model/codec
   và bộ mã hóa FFmpeg đi kèm package imageio-ffmpeg. Đợi “Sẵn sàng”.
4. Dán lời thoại hoặc mở tệp .txt UTF-8. Chọn giọng và cấu hình, bấm Tạo và lưu MP3.

Tùy chỉnh
- Chọn trong các giọng nam/nữ được mô hình cung cấp. Minh Đức là mặc định nếu có.
- Cấu hình Kể chuyện, Giải thích rõ, Bản tin gọn và Tự nhiên là các bộ thông số
  gợi ý. Chọn Kể chuyện để dùng Minh Đức, Giải thích rõ để dùng Mai Anh,
  hoặc Tự nhiên để dùng Hải Đăng nếu model có các giọng đó. Có thể đổi lại giọng
  và thông số riêng. Các bộ này không giả lập giọng ElevenLabs.
- Tốc độ 0,75–1,35× giữ cao độ bằng FFmpeg; ngắt nghỉ 0,6–1,8×
  điều chỉnh khoảng lặng tương đối. Âm lượng từ −9 đến +6 dB, có giới hạn chống vỡ tiếng.
- Độ đọc: Ổn định, Cân bằng, Biến hóa hơn. Mức này ảnh hưởng độ biến thiên
  của quá trình tạo giọng, không phải thanh Stability của ElevenLabs.
- MP3 mono 48 kHz, chọn 128/160/192 kbps; có thể chọn WAV PCM16 khi lưu.
- Bấm Nghe thử ở bảng bên phải để phát giọng đang chọn ngay trong Studio.
  Không cần chọn chỗ lưu. Tool dùng cùng tốc độ, ngắt nghỉ, âm lượng và độ
  biến hóa đang đặt. Mặc định dùng một câu mẫu cố định để dễ so các giọng.
  Muốn nghe lời của mình thì tích Đọc thử đoạn đầu kịch bản.
  Dừng phát ngắt ngay mẫu đang phát. Dừng xử lý ngắt sau đoạn đang tạo.
- Nút Mở tệp vừa xuất mở MP3/WAV trong trình phát mặc định trên Windows.
- Không cần tài khoản, API hay credit. Văn bản được xử lý trên CPU của máy.
  Sau khi đã cài đủ thư viện và model, có thể chạy ngoại tuyến.
- Không hỗ trợ giọng Tùng Đặng/ElevenLabs hoặc nhân bản giọng.
- Giọng cài sẵn của VieNeu: https://huggingface.co/pnnbao-ump/VieNeu-TTS-v3-Turbo

CLI trong CMD, chạy ở thư mục đã giải nén
  Mo_Tool.bat --voices
  Mo_Tool.bat --input "Mau_Kich_Ban.txt" --output "loi-doc.mp3" --speed 0.94 --pause 1.15 --gain 0 --bitrate 160
  Mo_Tool.bat --input "Mau_Kich_Ban.txt" --output "loi-doc.wav"
CLI thay tệp đích nếu đã có; chế độ giao diện dùng hộp lưu tệp chuẩn.

Khắc phục
- Giọng bị méo trên CPU cũ: thử Mo_Tool_Tuong_Thich.bat (FP32, tải model lớn hơn).
- Nếu ONNX báo thiếu Visual C++ Runtime, tải bản x64 từ Microsoft:
  https://learn.microsoft.com/cpp/windows/latest-supported-vc-redist
- Lần đầu phải truy cập được PyPI và Hugging Face.
- Đã kiểm tra tạo mẫu WAV và xuất MP3 bằng engine trên Linux.
  Chưa kiểm tra phát tiếng trong giao diện Windows.


CLONE ĐỌC ANH–VIỆT (Mo_Web_Clone.bat)
- Chọn Giọng từ file mẫu. Với kịch bản chỉ tiếng Anh, chọn Toàn bộ là tiếng Anh.
- Trong kịch bản trộn hai tiếng, máy tự nhận diện. Với từ dễ nhầm, bôi đen
  cụm tiếng Anh và bấm Đánh dấu tiếng Anh, hoặc viết [en]to[/en].
  Ví dụ: Đọc to và rõ nhé. Hãy nghe từ [en]to[/en] trong câu này.
- Nghe thử đọc tối đa hai đoạn đầu theo đúng chế độ xuất MP3.
- Mẫu tốt: một người, 5–8 giây nói rõ, không nhạc, không vang và không
  bị vỡ tiếng. Có thể thử lọc nhiễu nếu mẫu có tiếng nền nhẹ; với mẫu
  sạch nên để tắt. Chất giọng và giọng Anh phụ thuộc mẫu và mô hình,
  không bảo đảm giống hệt. Chỉ dùng giọng của mình hoặc được phép.
