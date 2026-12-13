FROM debian:bookworm-slim@sha256:e67eeead736ff7bbe258ef088bff683635c561b1fcfefad0806c1df4ab49ce0e
RUN apt-get update && apt-get install -y --no-install-recommends build-essential openjdk-17-jdk-headless ca-certificates git unzip libgl1 libx11-6 libxrandr2 libxi6 libxcursor1 libxinerama1 && rm -rf /var/lib/apt/lists/*
COPY roborio /root/wpilib/2026/roborio
COPY maven /root/wpilib/2026/maven
ENV GRADLE_USER_HOME=/cache/gradle
