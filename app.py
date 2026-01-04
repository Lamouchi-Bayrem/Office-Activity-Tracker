from flask import Flask, render_template, request, jsonify
from flask_socketio import SocketIO, emit
import cv2
import numpy as np
from ultralytics import YOLO
from datetime import datetime
import time
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph
from reportlab.lib.styles import getSampleStyleSheet
import threading
import os

app = Flask(__name__)
socketio = SocketIO(app)

# Initialize YOLOv8 model
model = YOLO('yolov8n.pt')  # Using nano model for simplicity
video_source = None
rois = []  # List to store Region of Interest coordinates
zone_counts = {}  # Dictionary to track employees per zone
zone_timestamps = {}  # Dictionary to track time spent in zones
employee_data = {}  # Dictionary to store employee tracking data

# Video processing thread
processing_thread = None
is_running = False

def process_video():
    global is_running
    cap = cv2.VideoCapture(video_source)
    if not cap.isOpened():
        socketio.emit('error', {'message': 'Failed to open video source'})
        return
    
    while is_running:
        ret, frame = cap.read()
        if not ret:
            break

        # Perform YOLOv8 detection
        results = model(frame)
        detections = results[0].boxes.data.cpu().numpy()

        # Track employees in ROIs
        current_counts = {f"Zone {i+1}": 0 for i in range(len(rois))}
        current_time = time.time()

        for det in detections:
            x1, y1, x2, y2, conf, cls = det
            if cls == 0:  # Assuming class 0 is person
                center = ((x1 + x2) / 2, (y1 + y2) / 2)
                employee_id = f"EMP_{int(time.time())}"  # Simple ID generation
                
                # Check which ROI the employee is in
                for i, roi in enumerate(rois):
                    if (roi['x1'] < center[0] < roi['x2'] and 
                        roi['y1'] < center[1] < roi['y2']):
                        current_counts[f"Zone {i+1}"] += 1
                        
                        # Log time spent
                        if employee_id not in zone_timestamps:
                            zone_timestamps[employee_id] = {}
                        if f"Zone {i+1}" not in zone_timestamps[employee_id]:
                            zone_timestamps[employee_id][f"Zone {i+1}"] = []
                        zone_timestamps[employee_id][f"Zone {i+1}"].append(current_time)
                        
                        # Draw ROI and detection
                        cv2.rectangle(frame, (int(x1), int(y1)), (int(x2), int(y2)), (0, 255, 0), 2)
                        cv2.putText(frame, f"ID: {employee_id}", (int(x1), int(y1)-10),
                                  cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 0), 2)

        # Draw ROIs
        for i, roi in enumerate(rois):
            cv2.rectangle(frame, (roi['x1'], roi['y1']), (roi['x2'], roi['y2']), (255, 0, 0), 2)
            cv2.putText(frame, f"Zone {i+1}", (roi['x1'], roi['y1']-10),
                       cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 0, 0), 2)

        # Convert frame to JPEG for streaming
        _, buffer = cv2.imencode('.jpg', frame)
        frame_data = buffer.tobytes()
        
        # Update zone counts
        zone_counts.update(current_counts)
        
        # Emit updates to frontend
        socketio.emit('video_frame', {'frame': frame_data.hex(), 'counts': zone_counts})
        socketio.sleep(0.033)  # Approx 30 FPS

    cap.release()

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/upload_video', methods=['POST'])
def upload_video():
    global video_source, is_running, processing_thread
    if 'file' in request.files:
        file = request.files['file']
        if file.filename:
            video_source = os.path.join('uploads', file.filename)
            file.save(video_source)
            is_running = True
            processing_thread = threading.Thread(target=process_video)
            processing_thread.start()
            return jsonify({'status': 'success'})
    return jsonify({'status': 'error', 'message': 'No file uploaded'})

@socketio.on('add_roi')
def handle_add_roi(data):
    rois.append({
        'x1': int(data['x1']),
        'y1': int(data['y1']),
        'x2': int(data['x2']),
        'y2': int(data['y2'])
    })
    zone_counts[f"Zone {len(rois)}"] = 0
    emit('roi_updated', {'rois': rois})

@socketio.on('remove_roi')
def handle_remove_roi(data):
    index = data['index']
    if 0 <= index < len(rois):
        del rois[index]
        del zone_counts[f"Zone {index+1}"]
        emit('roi_updated', {'rois': rois})

@app.route('/generate_report')
def generate_report():
    pdf_file = f"employee_report_{int(time.time())}.pdf"
    doc = SimpleDocTemplate(pdf_file, pagesize=letter)
    styles = getSampleStyleSheet()
    
    elements = []
    elements.append(Paragraph("Employee Tracking Report", styles['Title']))
    elements.append(Paragraph(f"Generated: {datetime.now()}", styles['Normal']))
    
    # Create table data
    table_data = [['Zone', 'Employee Count', 'Average Time Spent (s)']]
    for zone in zone_counts:
        count = zone_counts[zone]
        avg_time = 0
        for emp_id, times in zone_timestamps.items():
            if zone in times:
                time_diffs = [times[zone][i+1] - times[zone][i] 
                            for i in range(0, len(times[zone])-1, 2)]
                avg_time += sum(time_diffs) / len(time_diffs) if time_diffs else 0
        avg_time = avg_time / len(zone_timestamps) if zone_timestamps else 0
        table_data.append([zone, str(count), f"{avg_time:.2f}"])

    # Create table
    table = Table(table_data)
    table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, 0), 14),
        ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
        ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
        ('GRID', (0, 0), (-1, -1), 1, colors.black)
    ]))
    elements.append(table)
    
    doc.build(elements)
    return jsonify({'status': 'success', 'filename': pdf_file})

@socketio.on('disconnect')
def handle_disconnect():
    global is_running
    is_running = False
    if processing_thread:
        processing_thread.join()

if __name__ == '__main__':
    os.makedirs('uploads', exist_ok=True)
    socketio.run(app, debug=True)