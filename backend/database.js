// database.js - Complete Database Setup
const mongoose = require('mongoose');
const redis = require('redis');

class DatabaseManager {
    constructor() {
        this.mongoConnected = false;
        this.redisConnected = false;
    }

    async connectMongo() {
        try {
            await mongoose.connect('mongodb://localhost:27017/recommendation-engine', {
                useNewUrlParser: true,
                useUnifiedTopology: true,
                maxPoolSize: 10
            });
            this.mongoConnected = true;
            console.log('✅ MongoDB connected successfully');
            
            // Create indexes
            await this.createIndexes();
        } catch (error) {
            console.error('❌ MongoDB connection error:', error);
        }
    }

    async connectRedis() {
        try {
            this.redisClient = redis.createClient({
                host: 'localhost',
                port: 6379
            });
            
            this.redisClient.on('connect', () => {
                this.redisConnected = true;
                console.log('✅ Redis connected successfully');
            });
            
            this.redisClient.on('error', (err) => {
                console.error('❌ Redis error:', err);
            });
            
            await this.redisClient.connect();
        } catch (error) {
            console.error('❌ Redis connection error:', error);
        }
    }

    async createIndexes() {
        try {
            // Create indexes for performance
            await mongoose.connection.collection('userinteractions').createIndex({ userId: 1, timestamp: -1 });
            await mongoose.connection.collection('userinteractions').createIndex({ itemId: 1 });
            await mongoose.connection.collection('recommendations').createIndex({ userId: 1, generatedAt: -1 });
            await mongoose.connection.collection('features').createIndex({ userId: 1 });
            
            console.log('✅ Database indexes created');
        } catch (error) {
            console.error('❌ Error creating indexes:', error);
        }
    }

    async cacheData(key, data, ttl = 3600) {
        if (!this.redisConnected) return null;
        try {
            await this.redisClient.setEx(key, ttl, JSON.stringify(data));
            return true;
        } catch (error) {
            console.error('Redis cache error:', error);
            return false;
        }
    }

    async getCachedData(key) {
        if (!this.redisConnected) return null;
        try {
            const data = await this.redisClient.get(key);
            return data ? JSON.parse(data) : null;
        } catch (error) {
            console.error('Redis get error:', error);
            return null;
        }
    }

    async getRecentInteractions(userId, limit = 100) {
        try {
            return await mongoose.model('UserInteraction')
                .find({ userId })
                .sort({ timestamp: -1 })
                .limit(limit)
                .lean();
        } catch (error) {
            console.error('Error getting interactions:', error);
            return [];
        }
    }

    async getUserFeatures(userId) {
        try {
            // Check cache first
            const cacheKey = `features:${userId}`;
            const cached = await this.getCachedData(cacheKey);
            if (cached) return cached;

            // Get from database
            const features = await mongoose.model('Feature')
                .findOne({ userId })
                .lean();

            if (features) {
                await this.cacheData(cacheKey, features, 300); // Cache for 5 minutes
            }

            return features;
        } catch (error) {
            console.error('Error getting features:', error);
            return null;
        }
    }

    async saveRecommendation(userId, recommendations, modelVersion = 'v1.0') {
        try {
            const recommendation = new mongoose.model('Recommendation')({
                userId,
                recommendations,
                modelVersion,
                generatedAt: new Date()
            });
            
            await recommendation.save();
            
            // Cache the recommendation
            const cacheKey = `recommendations:${userId}:latest`;
            await this.cacheData(cacheKey, recommendation, 600); // Cache for 10 minutes
            
            return recommendation;
        } catch (error) {
            console.error('Error saving recommendation:', error);
            throw error;
        }
    }

    async getDashboardMetrics() {
        try {
            const [
                totalUsers,
                totalInteractions,
                totalRecommendations,
                activeToday
            ] = await Promise.all([
                mongoose.model('User').countDocuments(),
                mongoose.model('UserInteraction').countDocuments(),
                mongoose.model('Recommendation').countDocuments(),
                mongoose.model('UserInteraction')
                    .countDocuments({
                        timestamp: { $gte: new Date(Date.now() - 24 * 60 * 60 * 1000) }
                    })
            ]);

            return {
                totalUsers,
                totalInteractions,
                totalRecommendations,
                activeToday,
                avgInteractionsPerUser: totalInteractions / (totalUsers || 1)
            };
        } catch (error) {
            console.error('Error getting dashboard metrics:', error);
            return null;
        }
    }
}

module.exports = new DatabaseManager();