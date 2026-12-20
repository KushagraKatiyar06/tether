std_msgs/Header header    # stamp = the camera frame's stamp, used to measure latency
bool occupied             # intruder inside the danger zone -> STOPPED
bool near                 # intruder inside the warning band -> SLOWED
float32 intruder_area_px  # for debugging and tuning thresholds
