#include <iostream>
#include <fstream>
#include <string>
#include <array>
#include <vector>
#include <regex>
#include <chrono>
#include <iomanip>
#include <sstream>
#include <csignal>
#include <cstring>
#include <cstdlib>
#include <cmath>

#ifdef _WIN32
    #include <winsock2.h>
    #include <ws2tcpip.h>
    #pragma comment(lib, "ws2_32.lib")
#else
    #include <sys/socket.h>
    #include <netinet/in.h>
    #include <arpa/inet.h>
    #include <unistd.h>
    #define SOCKET int
    #define INVALID_SOCKET -1
    #define SOCKET_ERROR -1
    #define closesocket close
#endif

// Configuration
constexpr const char* UDP_IP = "0.0.0.0";
constexpr int UDP_PORT = 59152;
constexpr int BUFFER_SIZE = 4096;
constexpr double CYCLE_TIME = 0.004;            // RSI cycle time in seconds (4ms)

// Motion parameters (configurable)
constexpr double MAX_JOINT_ANGLE = 10.0;        // Maximum movement in degrees
constexpr double MAX_SPEED = 4.0;               // Maximum speed in degrees per second
constexpr double MAX_ACCELERATION = 1.5;       // Maximum acceleration in degrees per second^2

// Derived limits per cycle
// Speed: deg/s * s/cycle = deg/cycle
constexpr double MAX_SPEED_PER_CYCLE = MAX_SPEED * CYCLE_TIME;
// Acceleration changes speed (deg/cycle) each cycle:
// (deg/s²) * (s/cycle)² = deg/cycle per cycle
constexpr double MAX_ACCEL_PER_CYCLE = MAX_ACCELERATION * CYCLE_TIME * CYCLE_TIME;

// Motion state
int motionDirection = 1;      // 1 = moving forward, -1 = moving backward
double currentSpeed = 0.0;    // Current speed in degrees per cycle (signed)

// Global flag for graceful shutdown
volatile bool running = true;

#ifdef _WIN32
BOOL WINAPI ConsoleHandler(DWORD signal) {
    if (signal == CTRL_C_EVENT || signal == CTRL_BREAK_EVENT) {
        std::cout << "\nStopping KUKA RSI Controller..." << std::endl;
        running = false;
        return TRUE;
    }
    return FALSE;
}
#else
void signalHandler(int signum) {
    std::cout << "\nStopping KUKA RSI Controller..." << std::endl;
    running = false;
}
#endif

struct RsiData {
    std::array<double, 6> joints;
    long long ipoc;
};

std::string getCurrentTimestamp() {
    auto now = std::chrono::system_clock::now();
    auto time = std::chrono::system_clock::to_time_t(now);
    auto ms = std::chrono::duration_cast<std::chrono::milliseconds>(
        now.time_since_epoch()) % 1000;
    
    std::stringstream ss;
#ifdef _WIN32
    struct tm timeinfo;
    localtime_s(&timeinfo, &time);
    ss << std::put_time(&timeinfo, "%Y-%m-%d %H:%M:%S");
#else
    ss << std::put_time(std::localtime(&time), "%Y-%m-%d %H:%M:%S");
#endif
    ss << "." << std::setfill('0') << std::setw(3) << ms.count();
    return ss.str();
}

RsiData parseRsiData(const std::string& data) {
    RsiData result;
    result.joints.fill(0.0);
    result.ipoc = 0;
    
    // Extract joint positions from AIPos
    std::regex aiposRegex(
        R"regex(<AIPos\s+A1="([^"]+)"\s+A2="([^"]+)"\s+A3="([^"]+)"\s+A4="([^"]+)"\s+A5="([^"]+)"\s+A6="([^"]+)")regex");
    std::smatch aiposMatch;
    if (std::regex_search(data, aiposMatch, aiposRegex)) {
        for (int i = 0; i < 6; ++i) {
            result.joints[i] = std::stod(aiposMatch[i + 1].str());
        }
    }
    
    // Extract IPOC
    std::regex ipocRegex(R"(<IPOC>(\d+)</IPOC>)");
    std::smatch ipocMatch;
    if (std::regex_search(data, ipocMatch, ipocRegex)) {
        result.ipoc = std::stoll(ipocMatch[1].str());
    }
    
    return result;
}

// Track cumulative correction for back-and-forth motion
double cumulativeCorrection = 0.0;

// Calculate stopping distance at current speed with max deceleration
double calculateStoppingDistance(double speedPerCycle) {
    // Convert speed from deg/cycle to deg/s
    double speedPerSec = std::abs(speedPerCycle) / CYCLE_TIME;
    // d = v^2 / (2*a) - kinematic equation for stopping distance
    // Units: (deg/s)^2 / (deg/s^2) = deg
    return (speedPerSec * speedPerSec) / (2.0 * MAX_ACCELERATION);
}

std::pair<std::string, double> createRsiResponse(long long ipoc) {
    // Target speed based on direction
    double targetSpeed = motionDirection * MAX_SPEED_PER_CYCLE;
    
    // Calculate distance to the limit in current direction
    double distanceToLimit;
    if (motionDirection > 0) {
        distanceToLimit = MAX_JOINT_ANGLE - cumulativeCorrection;
    } else {
        distanceToLimit = cumulativeCorrection - (-MAX_JOINT_ANGLE);
    }
    
    // Calculate stopping distance at current speed
    double stoppingDistance = calculateStoppingDistance(currentSpeed);
    
    // Determine if we need to decelerate
    bool needToDecelerate = (stoppingDistance >= distanceToLimit - 0.001);
    
    if (needToDecelerate) {
        // Decelerate: reduce speed magnitude toward zero
        if (currentSpeed > 0) {
            currentSpeed -= MAX_ACCEL_PER_CYCLE;
            if (currentSpeed < 0) currentSpeed = 0;
        } else if (currentSpeed < 0) {
            currentSpeed += MAX_ACCEL_PER_CYCLE;
            if (currentSpeed > 0) currentSpeed = 0;
        }
        
        // Check if we've stopped at the limit - reverse direction
        if (std::abs(currentSpeed) < 0.0001 && distanceToLimit < 0.01) {
            motionDirection = -motionDirection;
            if (motionDirection > 0) {
                std::cout << "  >>> Reached -" << MAX_JOINT_ANGLE << " degrees, reversing direction <<<" << std::endl;
            } else {
                std::cout << "  >>> Reached +" << MAX_JOINT_ANGLE << " degrees, reversing direction <<<" << std::endl;
            }
        }
    } else {
        // Accelerate toward target speed
        if (currentSpeed < targetSpeed) {
            currentSpeed += MAX_ACCEL_PER_CYCLE;
            if (currentSpeed > targetSpeed) currentSpeed = targetSpeed;
        } else if (currentSpeed > targetSpeed) {
            currentSpeed -= MAX_ACCEL_PER_CYCLE;
            if (currentSpeed < targetSpeed) currentSpeed = targetSpeed;
        }
    }
    
    // Apply speed to position
    cumulativeCorrection += currentSpeed;
    
    // Clamp position to limits (safety)
    if (cumulativeCorrection > MAX_JOINT_ANGLE) {
        cumulativeCorrection = MAX_JOINT_ANGLE;
    } else if (cumulativeCorrection < -MAX_JOINT_ANGLE) {
        cumulativeCorrection = -MAX_JOINT_ANGLE;
    }
    
    // Build KUKA RSI compatible XML response
    // Format: <Sen Type="SENTYPE"><AK A1="..." A2="..." .../><IPOC>value</IPOC></Sen>
    // - Type must match SENTYPE from RSI config (KukaRsiDriver)
    // - AK contains joint correction values (relative offsets)
    // - IPOC must echo the received IPOC value for synchronization
    std::stringstream ss;
    ss << std::fixed << std::setprecision(4);
    ss << "<Sen Type=\"KukaRsiDriver\">"
       << "<AK "
       << "A1=\"0.0000\" "
       << "A2=\"0.0000\" "
       << "A3=\"0.0000\" "
       << "A4=\"" << cumulativeCorrection << "\" "
       << "A5=\"" << cumulativeCorrection << "\" "
       << "A6=\"" << cumulativeCorrection << "\"/>"
       << "<IPOC>" << ipoc << "</IPOC>"
       << "</Sen>";
    
    return {ss.str(), cumulativeCorrection};
}

int main() {
    // Set up signal handler for Ctrl+C
#ifdef _WIN32
    SetConsoleCtrlHandler(ConsoleHandler, TRUE);
#else
    signal(SIGINT, signalHandler);
#endif
    
#ifdef _WIN32
    // Initialize Winsock
    WSADATA wsaData;
    if (WSAStartup(MAKEWORD(2, 2), &wsaData) != 0) {
        std::cerr << "WSAStartup failed" << std::endl;
        return 1;
    }
#endif
    
    // Create UDP socket
    SOCKET sock = socket(AF_INET, SOCK_DGRAM, IPPROTO_UDP);
    if (sock == INVALID_SOCKET) {
        std::cerr << "Failed to create socket" << std::endl;
#ifdef _WIN32
        WSACleanup();
#endif
        return 1;
    }
    
    // Set socket timeout (1 second)
#ifdef _WIN32
    DWORD timeout = 1000;
    setsockopt(sock, SOL_SOCKET, SO_RCVTIMEO, (const char*)&timeout, sizeof(timeout));
#else
    struct timeval tv;
    tv.tv_sec = 1;
    tv.tv_usec = 0;
    setsockopt(sock, SOL_SOCKET, SO_RCVTIMEO, &tv, sizeof(tv));
#endif
    
    // Bind socket
    struct sockaddr_in serverAddr;
    std::memset(&serverAddr, 0, sizeof(serverAddr));
    serverAddr.sin_family = AF_INET;
    serverAddr.sin_port = htons(UDP_PORT);
    serverAddr.sin_addr.s_addr = INADDR_ANY;
    
    if (bind(sock, (struct sockaddr*)&serverAddr, sizeof(serverAddr)) == SOCKET_ERROR) {
        std::cerr << "Bind failed" << std::endl;
        closesocket(sock);
#ifdef _WIN32
        WSACleanup();
#endif
        return 1;
    }
    
    int cycleCount = 0;
    
    // Open CSV file for logging
    std::ofstream logFile("joint_data.csv");
    logFile << "cycle,current_A1,current_A2,current_A3,current_A4,current_A5,current_A6,";
    logFile << "cmd_A1,cmd_A2,cmd_A3,cmd_A4,cmd_A5,cmd_A6,speed_deg_per_s" << std::endl;
    
    // Store initial joint positions for absolute commanded calculation
    std::array<double, 6> initialJoints = {0, 0, 0, 0, 0, 0};
    bool initialSet = false;
    
    std::cout << "KUKA RSI Controller listening on port " << UDP_PORT 
              << "... (Press Ctrl+C to stop)" << std::endl;
    std::cout << "Motion parameters:" << std::endl;
    std::cout << "  Max speed:        " << MAX_SPEED << " deg/s" << std::endl;
    std::cout << "  Max acceleration: " << MAX_ACCELERATION << " deg/s^2" << std::endl;
    std::cout << "  Max position:     +/- " << MAX_JOINT_ANGLE << " degrees (back-and-forth)" << std::endl;
    std::cout << "  Cycle time:       " << (CYCLE_TIME * 1000) << " ms" << std::endl;
    std::cout << "Logging to: joint_data.csv" << std::endl;
    std::cout << std::string(60, '-') << std::endl;
    
    char buffer[BUFFER_SIZE];
    struct sockaddr_in clientAddr;
    socklen_t clientAddrLen = sizeof(clientAddr);
    
    while (running) {
        std::memset(buffer, 0, BUFFER_SIZE);
        
        int recvLen = recvfrom(sock, buffer, BUFFER_SIZE - 1, 0,
                               (struct sockaddr*)&clientAddr, &clientAddrLen);
        
        if (recvLen == SOCKET_ERROR) {
            // Timeout or error - continue listening
            continue;
        }
        
        std::string timestamp = getCurrentTimestamp();
        std::string data(buffer, recvLen);
        
        // Get sender info
        char senderIp[INET_ADDRSTRLEN];
        inet_ntop(AF_INET, &clientAddr.sin_addr, senderIp, INET_ADDRSTRLEN);
        int senderPort = ntohs(clientAddr.sin_port);
        
        // Parse RSI data
        RsiData rsiData = parseRsiData(data);
        
        // Store initial joint positions on first packet
        if (!initialSet) {
            initialJoints = rsiData.joints;
            initialSet = true;
        }
        
        // Print received data (compact)
        std::cout << std::fixed;
        std::cout << "[" << timestamp << "] Cycle " << (cycleCount + 1) 
                  << " | IPOC: " << rsiData.ipoc 
                  << " | From: " << senderIp << ":" << senderPort << std::endl;
        
        std::cout << std::setprecision(2);
        std::cout << "  IN  (absolute): A1=" << rsiData.joints[0] 
                  << " A2=" << rsiData.joints[1]
                  << " A3=" << rsiData.joints[2]
                  << " A4=" << rsiData.joints[3]
                  << " A5=" << rsiData.joints[4]
                  << " A6=" << rsiData.joints[5] << std::endl;
        
        // Increment cycle counter
        cycleCount++;
        
        // Create and send response
        auto [response, correction] = createRsiResponse(rsiData.ipoc);
        
        // Calculate absolute commanded joint positions
        std::array<double, 6> cmdJoints;
        cmdJoints[0] = initialJoints[0];  // A1 no correction
        cmdJoints[1] = initialJoints[1];  // A2 no correction
        cmdJoints[2] = initialJoints[2];  // A3 no correction
        cmdJoints[3] = initialJoints[3] + correction;  // A4 with correction
        cmdJoints[4] = initialJoints[4] + correction;  // A5 with correction
        cmdJoints[5] = initialJoints[5] + correction;  // A6 with correction
        
        // Log to CSV file (include speed in deg/s)
        double speedDegPerSec = currentSpeed / CYCLE_TIME;
        logFile << std::fixed << std::setprecision(6);
        logFile << cycleCount << ",";
        logFile << rsiData.joints[0] << "," << rsiData.joints[1] << "," << rsiData.joints[2] << ",";
        logFile << rsiData.joints[3] << "," << rsiData.joints[4] << "," << rsiData.joints[5] << ",";
        logFile << cmdJoints[0] << "," << cmdJoints[1] << "," << cmdJoints[2] << ",";
        logFile << cmdJoints[3] << "," << cmdJoints[4] << "," << cmdJoints[5] << ",";
        logFile << speedDegPerSec << std::endl;
        
        std::cout << std::setprecision(4);
        std::cout << "  OUT (relative): A1=0.00 A2=0.00 A3=0.00 A4=" << correction 
                  << " A5=" << correction << " A6=" << correction << std::endl;
        
        sendto(sock, response.c_str(), response.length(), 0,
               (struct sockaddr*)&clientAddr, clientAddrLen);
    }
    
    closesocket(sock);
#ifdef _WIN32
    WSACleanup();
#endif
    
    // Close log file
    logFile.close();
    std::cout << "\nData saved to joint_data.csv" << std::endl;
    
    // Run plotting script
    std::cout << "Generating plot..." << std::endl;
    system("python plot_joints.py");
    
    return 0;
}
