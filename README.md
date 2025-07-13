# 🗓️ Intelligent Calendar Scheduling System

## 🎯 Our Main Targets

- **Scalability**: Built to scale across multiple users, events, and agents in a distributed system.
- **Flexibility**: Designed to accommodate various algorithms, custom weightings, and bias mechanisms tailored to different scheduling priorities.
- **Data Security**: Follows a **decentralized architecture** where each agent independently represents a person and their calendar, ensuring privacy and data isolation.
- **Latency Optimization**: Leveraging custom caching strategies and vLLM performance tuning to reduce response times for real-time scheduling demands.

**it might not be the fastest!! but it has the most scalable approach!! we have focused on timeslots selection !! based on timezones of users,time of day!** 

> ✅ For the **AMD Hackathon**, we implemented a **single agent handling all tasks**, but the system is designed to support **multiple agents**, each corresponding to individual calendars. These agents interact through a **block-type decentralized calendar server** facilitated by **NATS JetStream** for reliable communication.

### 🔒 **Security & Privacy**
- Decentralized design ensures each agent processes only its corresponding user data.
- Reduces the risk of data leakage and central point failures.
- All communication between agents and servers is secured via token authentication and controlled message flows.

### 🚀 **Why NATS JetStream?**
- **Persistence**: Guarantees message delivery with durability.
- **At-Least-Once Delivery**: Ensures no critical scheduling information is lost.
- **Scalability**: Efficiently manages millions of messages across distributed agents.
- **Stream Replay**: Ability to replay past messages for auditing and debugging.
- **Backpressure Handling**: Prevents overloading slower clients with intelligent flow control.

### ⚡ **vLLM Deployment & Latency Optimizations**

We **deployed our own custom LLM inference server** without relying on LangChain or any off-the-shelf agent framework. The vLLM server was optimized with:

HIP_VISIBLE_DEVICES=0 vllm serve /home/user/Models/deepseek-ai/DeepSeek-R1-Distill-Llama-70B \
  --speculative-config '{"model":"/home/user/Models/deepseek-ai/DeepSeek-R1-Distill-Llama-8B","num_speculative_tokens":7}' \
  --gpu-memory-utilization 0.9 \
  --swap-space 16 \
  --disable-log-requests \
  --dtype float16 \
  --max-model-len 2048 \
  --tensor-parallel-size 1 \
  --host 0.0.0.0 \
  --port 3000 \
  --max-num-seqs 128 \
  --max-num-batched-tokens 2048 \
  --distributed-executor-backend "mp" bash


We built a sophisticated calendar scheduling system that uses **speculative decoding** with **DeepSeek Distilled Llama 70B** and **7B models** on **AMD GPUs** with **ROCm**. This system intelligently extracts meeting constraints from emails and creates optimized time slots using advanced AI techniques.

---

## 🧠 Core Concepts & Logic

### 1. **Speculative Decoding Architecture**

**What it is**:  
A technique that uses a smaller, faster model to "guess" what the larger model will output, then validates with the larger model. This dramatically speeds up inference.

**How we implemented it**:
- **Large Model**: DeepSeek Distilled Llama 70B (high quality, slow)
- **Small Model**: Llama 7B (faster, lower quality)
- **Process**: Small model generates candidate tokens → Large model validates → Accept or reject tokens

**Benefits**:
- 2-3x faster inference
- Maintains quality of larger model
- Perfect for real-time calendar scheduling

---

### 2. **Multi-Modal Meeting Analysis**

**Email Content Processing**:
- **LLM Extraction**: Parses emails to extract:
  - Time constraints ("tomorrow", "next week", "Thursday")
  - Duration (defaults to 30 minutes)
  - Urgency level (urgent, very_urgent, normal, best_availability)
  - Precise time requests ("2 PM", "Friday 10:30")
  - Current context (date, time, month, year)

**Intelligent Mode Detection**:
- **Urgent**: ASAP, immediately, critical, emergency
- **Very Urgent**: CRITICAL, EMERGENCY, drop everything
- **Best Availability**: whenever works, flexible, convenient
- **Precise Time**: specific time requests
- **Normal**: regular meeting requests

---

### 3. **Advanced Slot Weighting Algorithm**

**Multi-Factor Weight Calculation**:

1. **Base Weight** (Conflict Detection):
   - Binary search for overlapping busy times
   - Casual vs. important event penalties
   - Weekend penalties

2. **Special Slot Penalties** (Local Time Based):
   - Early morning (< 8 AM): -0.3
   - Late evening (> 8 PM): -0.3
   - Weekend full-day: -1.0
   - Weekend partial: -1.0
   - Long duration (> 2 hours): -0.1 per hour

3. **Mode-Based Progression Penalties**:
   - **Urgent**: -0.02 per hour from range start
   - **Very Urgent**: -0.05 per hour from range start
   - **Best Availability**: No time penalties
   - **Normal**: Standard penalties apply

4. **Precise Time Weighting**:
   - Creates 11 slots around target time (5 before, 5 after, 1 exact)
   - Weight = 1.0 - (time_diff_hours * 0.1)
   - Closer slots get higher weights

---

### 4. **Distributed Architecture**

**Three-Component System**:

1. **Agent1** (Calendar Data Provider):
   - Google Calendar API integration
   - Parallel processing of multiple attendees
   - Token-based authentication
   - Returns busy slots in UTC format

2. **Server2** (AI-Powered Scheduler):
   - LLM-based constraint extraction
   - Advanced slot weighting algorithms
   - NATS messaging for real-time communication
   - SQLite database for event/slot management

3. **Client Applications**:
   - Web interfaces for testing
   - NATS subscribers for real-time updates
   - Calendar integration

---

### 5. **Real-Time Communication (NATS)**

**Message Patterns**:
- `calendar.client.user.*` - User-specific messages
- `calendar.client.general.*` - Broadcast messages
- `calendar.server.*` - Server-to-server communication
- `calendar.agent1.*` - Agent-specific messages

**Event Types**:
- Slot finalization notifications
- Meeting postponement alerts
- Health check monitoring
- Real-time updates

---

### 6. **Conflict Resolution & Optimization**

**Time-Based Indexing**:
- O(n log n) merge of busy slots
- O(log n) binary search for conflicts
- Efficient overlap detection

**Slot Creation Strategies**:
- **Normal Mode**: Full day slots (9 AM - 6 PM)
- **Precise Mode**: 11 slots around target time
- **Conflict Avoidance**: Skips occupied slots
- **Boundary Checking**: Ensures slots within day limits

---

### 7. **Error Handling & Resilience**

**LLM Request Management**:
- 3 parallel requests with 15-second timeout
- Health checks before requests
- Graceful fallback to default values
- Detailed error logging

**Database Operations**:
- Batch weight insertion for performance
- Transaction-based operations
- Connection pooling
- Indexed queries for speed

---

## 📈 Technical Stack

### **AI/ML Stack**:
- **Speculative Decoding**: Custom implementation
- **Large Model**: DeepSeek Distilled Llama 70B
- **Small Model**: Llama 7B
- **Framework**: vLLM with ROCm support
- **GPU**: AMD GPUs with ROCm drivers

### **Backend Stack**:
- **FastAPI**: High-performance async web framework
- **SQLite**: Lightweight database with indexing
- **NATS**: Real-time messaging system
- **Uvicorn**: ASGI server

### **Calendar Integration**:
- **Google Calendar API**: OAuth2 authentication
- **Parallel Processing**: ThreadPoolExecutor
- **Timezone Handling**: pytz and timezonefinder
- **Token Management**: Secure credential storage

### **Development Tools**:
- **Python 3.9+**: Async/await support
- **Pydantic**: Data validation
- **aiohttp**: Async HTTP client
- **requests**: Synchronous HTTP client

---

## 🚀 Performance Optimizations

### **Algorithmic Optimizations**:
1. **Binary Search Overlap**: O(log n) conflict detection
2. **Batch Database Operations**: Reduces I/O overhead
3. **Parallel LLM Requests**: 3 concurrent requests
4. **Indexed Queries**: Time-based database indexes
5. **Speculative Decoding**: 2-3x faster inference

### **System Optimizations**:
1. **Connection Pooling**: Reuse database connections
2. **Async Processing**: Non-blocking I/O operations
3. **Memory Management**: Efficient data structures
4. **Caching**: Reduce redundant API calls
5. **Error Recovery**: Graceful degradation

---

## 🔧 Key Features

### **Intelligent Meeting Scheduling**:
- Extracts constraints from natural language
- Handles urgency levels appropriately
- Creates optimal time slots
- Avoids conflicts automatically

### **Multi-Modal Support**:
- Precise time requests
- Relative time expressions
- Urgency-based scheduling
- Best availability matching

### **Real-Time Updates**:
- NATS messaging system
- Live slot finalization
- Meeting postponement alerts
- Health monitoring

### **Robust Error Handling**:
- LLM fallback mechanisms
- Database transaction safety
- Network timeout handling
- Graceful degradation

---

## 🎯 Use Cases

1. **Executive Assistants**: Automated meeting scheduling
2. **Team Coordinators**: Multi-person meeting optimization
3. **Calendar Apps**: Intelligent slot suggestions
4. **Email Clients**: Direct scheduling from emails
5. **Project Managers**: Deadline-aware scheduling

---

This system represents a significant advancement in AI-powered calendar scheduling, combining cutting-edge speculative decoding with practical business logic to create an intelligent, efficient, and user-friendly scheduling solution.
