# ml_model.py - Complete ML Recommendation Model
import numpy as np
import pandas as pd
from sklearn.decomposition import TruncatedSVD
from sklearn.preprocessing import StandardScaler
import tensorflow as tf
from tensorflow.keras.models import Model
from tensorflow.keras.layers import Input, Embedding, Flatten, Dot, Dense, Concatenate, Dropout
from tensorflow.keras.optimizers import Adam
import pickle
import json
from datetime import datetime
import joblib

class RecommendationModel:
    def __init__(self):
        self.user_encoder = {}
        self.item_encoder = {}
        self.reverse_user_encoder = {}
        self.reverse_item_encoder = {}
        self.model = None
        self.scaler = StandardScaler()
        self.svd = TruncatedSVD(n_components=50)
        
    def prepare_data(self, interactions_df):
        """Prepare data for model training"""
        # Encode users and items
        unique_users = interactions_df['user_id'].unique()
        unique_items = interactions_df['item_id'].unique()
        
        self.user_encoder = {user: idx for idx, user in enumerate(unique_users)}
        self.item_encoder = {item: idx for idx, item in enumerate(unique_items)}
        self.reverse_user_encoder = {idx: user for user, idx in self.user_encoder.items()}
        self.reverse_item_encoder = {idx: item for item, idx in self.item_encoder.items()}
        
        # Create encoded arrays
        user_ids = np.array([self.user_encoder[user] for user in interactions_df['user_id']])
        item_ids = np.array([self.item_encoder[item] for item in interactions_df['item_id']])
        
        # Create interaction matrix
        n_users = len(unique_users)
        n_items = len(unique_items)
        
        interaction_matrix = np.zeros((n_users, n_items))
        for user_id, item_id, rating in zip(user_ids, item_ids, interactions_df['rating']):
            interaction_matrix[user_id, item_id] = rating
            
        return user_ids, item_ids, interaction_matrix
    
    def build_collaborative_filtering(self, n_users, n_items, embedding_size=50):
        """Build neural collaborative filtering model"""
        # User embedding
        user_input = Input(shape=(1,), name='user_input')
        user_embedding = Embedding(n_users, embedding_size, name='user_embedding')(user_input)
        user_vec = Flatten()(user_embedding)
        
        # Item embedding
        item_input = Input(shape=(1,), name='item_input')
        item_embedding = Embedding(n_items, embedding_size, name='item_embedding')(item_input)
        item_vec = Flatten()(item_embedding)
        
        # Dot product and additional layers
        dot_product = Dot(axes=1)([user_vec, item_vec])
        
        # Concatenate and add dense layers
        concat = Concatenate()([user_vec, item_vec])
        dense = Dense(64, activation='relu')(concat)
        dense = Dropout(0.2)(dense)
        dense = Dense(32, activation='relu')(dense)
        dense = Dropout(0.2)(dense)
        
        # Final output
        output = Dense(1, activation='sigmoid')(dense)
        
        # Create model
        model = Model(inputs=[user_input, item_input], outputs=output)
        model.compile(optimizer=Adam(learning_rate=0.001), 
                     loss='binary_crossentropy', 
                     metrics=['accuracy'])
        
        return model
    
    def train(self, interactions_df, epochs=10, batch_size=64):
        """Train the recommendation model"""
        print("Preparing data...")
        user_ids, item_ids, interaction_matrix = self.prepare_data(interactions_df)
        
        # Create target (ratings)
        ratings = interactions_df['rating'].values
        
        print(f"Training data shape: Users={len(self.user_encoder)}, Items={len(self.item_encoder)}")
        
        # Build and train model
        self.model = self.build_collaborative_filtering(
            len(self.user_encoder), 
            len(self.item_encoder)
        )
        
        print("Training model...")
        history = self.model.fit(
            [user_ids, item_ids],
            ratings,
            epochs=epochs,
            batch_size=batch_size,
            validation_split=0.2,
            verbose=1
        )
        
        # Train SVD for similarity
        print("Training SVD for similarity...")
        self.svd.fit(interaction_matrix)
        
        return history
    
    def predict(self, user_id, item_ids=None, top_n=10):
        """Generate predictions for a user"""
        if user_id not in self.user_encoder:
            return self.get_popular_items(top_n)
        
        user_idx = self.user_encoder[user_id]
        
        if item_ids is None:
            # Predict for all items
            item_indices = np.arange(len(self.item_encoder))
        else:
            item_indices = [self.item_encoder[item] for item in item_ids if item in self.item_encoder]
        
        if not item_indices:
            return self.get_popular_items(top_n)
        
        # Create arrays for prediction
        user_array = np.full(len(item_indices), user_idx)
        item_array = np.array(item_indices)
        
        # Get predictions
        predictions = self.model.predict([user_array, item_array], verbose=0).flatten()
        
        # Combine with item IDs and sort
        results = list(zip([self.reverse_item_encoder[idx] for idx in item_indices], predictions))
        results.sort(key=lambda x: x[1], reverse=True)
        
        return results[:top_n]
    
    def get_similar_items(self, item_id, top_n=5):
        """Get similar items using SVD"""
        if item_id not in self.item_encoder:
            return []
        
        item_idx = self.item_encoder[item_id]
        item_vector = self.svd.components_[:, item_idx].reshape(1, -1)
        
        # Calculate similarities
        similarities = self.svd.components_.T @ item_vector.T
        similarities = similarities.flatten()
        
        # Get top similar items
        similar_indices = np.argsort(similarities)[::-1][1:top_n+1]
        
        return [(self.reverse_item_encoder[idx], similarities[idx]) 
                for idx in similar_indices]
    
    def get_popular_items(self, top_n=10):
        """Get most popular items"""
        # This would come from your interaction data
        popular_items = [
            ('item_001', 0.95),
            ('item_042', 0.92),
            ('item_015', 0.89),
            ('item_078', 0.87),
            ('item_123', 0.85),
            ('item_056', 0.82),
            ('item_089', 0.80),
            ('item_134', 0.78),
            ('item_067', 0.75),
            ('item_101', 0.72)
        ]
        return popular_items[:top_n]
    
    def save_model(self, path='models/recommendation_model'):
        """Save the trained model"""
        import os
        os.makedirs('models', exist_ok=True)
        
        # Save Keras model
        self.model.save(f'{path}.keras')
        
        # Save encoders and other components
        model_data = {
            'user_encoder': self.user_encoder,
            'item_encoder': self.item_encoder,
            'reverse_user_encoder': self.reverse_user_encoder,
            'reverse_item_encoder': self.reverse_item_encoder,
            'svd_components': self.svd.components_.tolist(),
            'metadata': {
                'n_users': len(self.user_encoder),
                'n_items': len(self.item_encoder),
                'trained_at': datetime.now().isoformat()
            }
        }
        
        with open(f'{path}_data.pkl', 'wb') as f:
            pickle.dump(model_data, f)
        
        print(f"Model saved to {path}")
    
    def load_model(self, path='models/recommendation_model'):
        """Load a trained model"""
        # Load Keras model
        self.model = tf.keras.models.load_model(f'{path}.keras')
        
        # Load encoders and other components
        with open(f'{path}_data.pkl', 'rb') as f:
            model_data = pickle.load(f)
        
        self.user_encoder = model_data['user_encoder']
        self.item_encoder = model_data['item_encoder']
        self.reverse_user_encoder = model_data['reverse_user_encoder']
        self.reverse_item_encoder = model_data['reverse_item_encoder']
        
        # Load SVD components
        svd_components = np.array(model_data['svd_components'])
        self.svd.components_ = svd_components
        
        print(f"Model loaded from {path}")
        print(f"Model info: {model_data['metadata']}")

# Example usage
if __name__ == "__main__":
    # Sample data
    data = {
        'user_id': ['user1', 'user1', 'user2', 'user2', 'user3', 'user3', 'user4', 'user4'],
        'item_id': ['item1', 'item2', 'item1', 'item3', 'item2', 'item4', 'item3', 'item4'],
        'rating': [1, 1, 1, 1, 1, 1, 1, 1]
    }
    
    df = pd.DataFrame(data)
    
    # Create and train model
    model = RecommendationModel()
    model.train(df, epochs=5)
    
    # Make predictions
    predictions = model.predict('user1', top_n=3)
    print(f"Recommendations for user1: {predictions}")
    
    # Save model
    model.save_model()