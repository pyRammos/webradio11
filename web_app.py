"""
Flask Web Application for Radio Recording System

This module provides the web interface for managing shows, podcasts, recordings,
and serves RSS feeds for podcast consumption.

Requirements covered:
- 5.2: RSS feed accessible at URL pattern /rss/{show-uuid}
- 6.7: Flask-based web interface
"""

import os
from flask import Flask, request, jsonify, render_template, send_file, Response
from werkzeug.exceptions import NotFound
import logging

from models import db_manager, Show, Recording, Podcast
from rss_generator import RSSGenerator
from filesystem_manager import FileSystemManager


def create_app(config=None):
    """
    Create and configure Flask application.
    
    Args:
        config: Optional configuration dictionary
        
    Returns:
        Configured Flask application
    """
    app = Flask(__name__)
    
    # Default configuration
    app.config.update({
        'DEBUG': True,
        'SECRET_KEY': 'dev-key-change-in-production',
        'BASE_URL': 'http://localhost:5000'
    })
    
    # Override with provided config
    if config:
        app.config.update(config)
    
    # Initialize components
    filesystem_manager = FileSystemManager()
    rss_generator = RSSGenerator(filesystem_manager, app.config['BASE_URL'])
    
    logger = logging.getLogger(__name__)
    
    @app.route('/')
    def index():
        """Home page showing system overview."""
        return jsonify({
            'message': 'Radio Recording System',
            'version': '1.0.0',
            'status': 'running'
        })
    
    @app.route('/rss/<show_uuid>')
    def rss_feed(show_uuid):
        """
        Serve RSS feed for a specific show.
        
        Args:
            show_uuid: UUID of the show
            
        Returns:
            RSS feed XML content with proper content type
            
        Validates: Requirements 5.2
        """
        try:
            # Get show from database
            show = db_manager.get_show_by_id(show_uuid)
            if not show:
                logger.warning(f"RSS feed requested for non-existent show: {show_uuid}")
                raise NotFound(f"Show with UUID {show_uuid} not found")
            
            # Get recordings for this show
            recordings = db_manager.get_recordings_by_show_id(show_uuid)
            
            # Get associated podcast metadata if available
            podcast = db_manager.get_podcast_by_show_id(show_uuid)
            
            # Generate RSS feed
            feed_content = rss_generator.generate_feed(show, recordings, podcast)
            
            # Return RSS feed with proper content type
            return Response(
                feed_content,
                mimetype='application/rss+xml',
                headers={
                    'Content-Type': 'application/rss+xml; charset=utf-8',
                    'Cache-Control': 'no-cache'
                }
            )
            
        except NotFound:
            raise
        except Exception as e:
            logger.error(f"Error serving RSS feed for show {show_uuid}: {e}")
            return jsonify({'error': 'Internal server error'}), 500
    
    @app.route('/recordings/<recording_id>/audio')
    def serve_recording_audio(recording_id):
        """
        Serve audio file for a specific recording.
        
        Args:
            recording_id: UUID of the recording
            
        Returns:
            Audio file with proper content type
        """
        try:
            # Get recording from database
            recording = db_manager.get_recording_by_id(recording_id)
            if not recording:
                raise NotFound(f"Recording with ID {recording_id} not found")
            
            # Check if file exists
            if not recording.file_path or not os.path.exists(recording.file_path):
                logger.warning(f"Audio file not found for recording {recording_id}: {recording.file_path}")
                raise NotFound("Audio file not found")
            
            # Serve the audio file
            return send_file(
                recording.file_path,
                as_attachment=False,
                mimetype=rss_generator._get_mime_type(recording.file_path)
            )
            
        except NotFound:
            raise
        except Exception as e:
            logger.error(f"Error serving audio for recording {recording_id}: {e}")
            return jsonify({'error': 'Internal server error'}), 500
    
    @app.route('/shows')
    def list_shows():
        """List all shows in the system."""
        try:
            shows = db_manager.get_all_shows()
            return jsonify([{
                'id': show.id,
                'name': show.name,
                'stream_url': show.stream_url,
                'output_format': show.output_format,
                'rss_url': rss_generator.get_feed_url(show),
                'created_at': show.created_at.isoformat() if show.created_at else None
            } for show in shows])
        except Exception as e:
            logger.error(f"Error listing shows: {e}")
            return jsonify({'error': 'Internal server error'}), 500
    
    @app.route('/shows/<show_id>')
    def get_show(show_id):
        """Get details for a specific show."""
        try:
            show = db_manager.get_show_by_id(show_id)
            if not show:
                raise NotFound(f"Show with ID {show_id} not found")
            
            # Get recordings for this show
            recordings = db_manager.get_recordings_by_show_id(show_id)
            
            return jsonify({
                'id': show.id,
                'name': show.name,
                'stream_url': show.stream_url,
                'output_format': show.output_format,
                'rss_url': rss_generator.get_feed_url(show),
                'created_at': show.created_at.isoformat() if show.created_at else None,
                'recording_count': len(recordings)
            })
        except NotFound:
            raise
        except Exception as e:
            logger.error(f"Error getting show {show_id}: {e}")
            return jsonify({'error': 'Internal server error'}), 500
    
    @app.route('/recordings')
    def list_recordings():
        """List all recordings in the system."""
        try:
            recordings = db_manager.get_all_recordings()
            return jsonify([{
                'id': recording.id,
                'show_id': recording.show_id,
                'status': recording.status,
                'start_time': recording.start_time.isoformat() if recording.start_time else None,
                'end_time': recording.end_time.isoformat() if recording.end_time else None,
                'duration_seconds': recording.duration_seconds,
                'file_size': recording.file_size,
                'file_path': recording.file_path
            } for recording in recordings])
        except Exception as e:
            logger.error(f"Error listing recordings: {e}")
            return jsonify({'error': 'Internal server error'}), 500
    
    @app.route('/health')
    def health_check():
        """Health check endpoint."""
        return jsonify({
            'status': 'healthy',
            'components': {
                'database': 'ok',
                'filesystem': 'ok',
                'rss_generator': 'ok'
            }
        })
    
    @app.errorhandler(404)
    def not_found(error):
        """Handle 404 errors."""
        return jsonify({'error': 'Not found'}), 404
    
    @app.errorhandler(500)
    def internal_error(error):
        """Handle 500 errors."""
        logger.error(f"Internal server error: {error}")
        return jsonify({'error': 'Internal server error'}), 500
    
    return app


def run_app(host='127.0.0.1', port=5000, debug=True):
    """
    Run the Flask application.
    
    Args:
        host: Host to bind to
        port: Port to bind to
        debug: Enable debug mode
    """
    app = create_app()
    app.run(host=host, port=port, debug=debug)


if __name__ == '__main__':
    run_app()