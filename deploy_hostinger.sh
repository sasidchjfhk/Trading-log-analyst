#!/bin/bash

# Update and install dependencies
sudo apt-get update
sudo apt-get install -y docker.io docker-compose git

# Clone the repository (if not already there)
if [ ! -d "Trading-log-analyst" ]; then
    git clone https://github.com/sasidchjfhk/Trading-log-analyst.git
    cd Trading-log-analyst
else
    cd Trading-log-analyst
    git pull origin main
fi

# Create .env file if it doesn't exist
if [ ! -f ".env" ]; then
    echo "Creating .env file... Please edit it with your API keys later."
    cp .env.example .env
fi

# Build and start the containers
sudo docker-compose up -d --build

echo "Deployment complete! API is running on http://$(curl -s ifconfig.me):8000"
